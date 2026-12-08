"""Exact, session-scoped temporal contract for the approved producer boundary.

This module implements the seven recommendations approved by both founders for
issue #48 (2026-12-08). It is intentionally independent from capture, inference
and persistence so that current consumers keep working while producers migrate
against explicit vectors.

The profile is about representation and provenance, not physical accuracy: a
nanosecond integer does not mean that a device can resolve one nanosecond.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
import math
import re
import time
from typing import Literal


MAX_NS = 2**63 - 1
NS_PER_SECOND = 1_000_000_000
TEMPORAL_PROFILE_VERSION = 1

TimeBasis = Literal["capture_monotonic", "video_position", "synthetic"]
TimeQuality = Literal["reported", "estimated", "generated"]
TemporalErrorCode = Literal[
    "invalid_timestamp",
    "invalid_origin",
    "invalid_frame_index",
    "invalid_gap",
    "invalid_coverage",
    "invalid_profile",
    "invalid_status",
    "incompatible_basis",
    "incompatible_quality",
    "non_monotonic",
    "session_reset_required",
    "session_mixed",
    "frame_index_regressed",
    "duplicate_frame_index",
    "duplicate_observation",
    "stale_session",
    "unsupported_version",
]

TIME_BASES: frozenset[str] = frozenset({"capture_monotonic", "video_position", "synthetic"})
TIME_QUALITIES: frozenset[str] = frozenset({"reported", "estimated", "generated"})
_QUALITIES_BY_BASIS: dict[str, frozenset[str]] = {
    "capture_monotonic": frozenset({"reported", "estimated"}),
    "video_position": frozenset({"reported", "estimated"}),
    "synthetic": frozenset({"generated"}),
}
OBSERVATION_STATUSES: frozenset[str] = frozenset(
    {"event", "observation", "skipped", "gap", "error", "abstain"}
)
CLOSE_REASONS: frozenset[str] = frozenset(
    {
        "source_closed",
        "cancelled",
        "interrupted",
        "duration_limit",
        "read_failed",
        "possible_truncation",
        "eof_or_decode_failure",
        "reset",
    }
)
_GAP_REASONS = CLOSE_REASONS | {"capture_gap"}

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_DECIMAL_NS = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)


class TemporalError(ValueError):
    """Stable, bounded error without payload data."""

    def __init__(self, code: TemporalErrorCode) -> None:
        super().__init__(code)
        self.code = code


def _uint63(value: object, *, code: TemporalErrorCode = "invalid_timestamp") -> int:
    if type(value) is not int or not 0 <= value <= MAX_NS:
        raise TemporalError(code)
    return value


def _positive(value: object, *, code: TemporalErrorCode = "invalid_profile") -> int:
    result = _uint63(value, code=code)
    if result == 0:
        raise TemporalError(code)
    return result


def _technical_id(value: object) -> str:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise TemporalError("invalid_profile")
    return value


def _round_half_even(numerator: int, denominator: int) -> int:
    """Round an exact non-negative ratio to nearest, ties to even."""
    if denominator <= 0:
        raise ValueError("Denominator must be positive")
    quotient, remainder = divmod(numerator, denominator)
    twice = 2 * remainder
    if twice > denominator or (twice == denominator and quotient % 2):
        quotient += 1
    return quotient


def ns_from_fraction(numerator: int, denominator: int) -> int:
    """Convert an exact positive-seconds fraction to rounded integer nanoseconds.

    The input is a mathematical fraction, not a decimal profile. Use
    ``ns_from_seconds`` when the source is an already-stored binary float.
    """
    if (
        type(numerator) is not int
        or type(denominator) is not int
        or numerator < 0
        or denominator <= 0
    ):
        raise TemporalError("invalid_timestamp")
    result = _round_half_even(numerator * NS_PER_SECOND, denominator)
    if result > MAX_NS:
        raise TemporalError("invalid_timestamp")
    return result


def ns_from_seconds(value: float | int) -> int:
    """Convert stored seconds once, using exact binary arithmetic.

    Floats are converted from their stored binary ratio with a single
    round-half-to-even step. Integers represent exact whole seconds. Booleans,
    decimals, strings and other non-canonical profiles are rejected.
    """
    if type(value) is int:
        if value < 0:
            raise TemporalError("invalid_timestamp")
        if value > MAX_NS // NS_PER_SECOND:
            raise TemporalError("invalid_timestamp")
        return value * NS_PER_SECOND
    if type(value) is not float:
        raise TemporalError("invalid_timestamp")
    if not math.isfinite(value) or value < 0:
        raise TemporalError("invalid_timestamp")
    numerator, denominator = value.as_integer_ratio()
    result = _round_half_even(numerator * NS_PER_SECOND, denominator)
    if result > MAX_NS:
        raise TemporalError("invalid_timestamp")
    return result


def to_decimal_string(value: int) -> str:
    """Render a uint63 as the canonical decimal string used at JS boundaries."""
    return str(_uint63(value))


def from_decimal_string(value: str) -> int:
    """Parse only the canonical decimal representation accepted at JS boundaries."""
    if type(value) is not str or _DECIMAL_NS.fullmatch(value) is None:
        raise TemporalError("invalid_timestamp")
    result = int(value)
    if result > MAX_NS:
        raise TemporalError("invalid_timestamp")
    return result


def require_profile_version(value: object) -> int:
    """Reject unknown profile versions before any write or conversion."""
    if type(value) is not int or value != TEMPORAL_PROFILE_VERSION:
        raise TemporalError("unsupported_version")
    return value


def backend_wall_clock_ns(clock_ns: Callable[[], int] = time.time_ns) -> int:
    """Read the backend wall clock, which is not comparable with session time."""
    try:
        value = clock_ns()
    except Exception:
        raise TemporalError("invalid_timestamp") from None
    return _uint63(value)


@dataclass(frozen=True, slots=True)
class SessionClock:
    """Declared origin semantics for one source session.

    ``resolution_ns`` is the effective declared resolution for this producer,
    not a claim about device accuracy. A live camera may report a coarse value
    while still emitting integer nanoseconds.
    """

    source_id: str
    session_id: str
    time_basis: TimeBasis
    time_quality: TimeQuality
    resolution_ns: int

    def __post_init__(self) -> None:
        _technical_id(self.source_id)
        _technical_id(self.session_id)
        if self.time_basis not in TIME_BASES:
            raise TemporalError("incompatible_basis")
        if self.time_quality not in _QUALITIES_BY_BASIS[self.time_basis]:
            raise TemporalError("incompatible_quality")
        _positive(self.resolution_ns)

    def relative_from_monotonic(self, origin_ns: int, now_ns: int) -> int:
        """Return session-relative nanoseconds from a live monotonic clock."""
        if self.time_basis != "capture_monotonic":
            raise TemporalError("incompatible_basis")
        origin = _uint63(origin_ns, code="invalid_origin")
        now = _uint63(now_ns)
        if now < origin:
            raise TemporalError("non_monotonic")
        return now - origin

    def relative_from_video_position(
        self, position_ns: int, *, origin_position_ns: int = 0
    ) -> int:
        """Normalize a reported video position to the session origin.

        The fallback for a file with no backend position keeps
        ``video_position`` as the basis but must declare ``estimated`` quality.
        """
        if self.time_basis != "video_position":
            raise TemporalError("incompatible_basis")
        position = _uint63(position_ns)
        origin = _uint63(origin_position_ns, code="invalid_origin")
        if position < origin:
            raise TemporalError("non_monotonic")
        return position - origin


@dataclass(frozen=True, slots=True)
class ObservationRef:
    """One observation identity used for stable ordering inside a session."""

    session_id: str
    timestamp_ns: int
    frame_index: int

    def __post_init__(self) -> None:
        _technical_id(self.session_id)
        _uint63(self.timestamp_ns)
        _uint63(self.frame_index, code="invalid_frame_index")


def stable_order(observations: Iterable[ObservationRef]) -> tuple[ObservationRef, ...]:
    """Sort by ``(timestamp_ns, frame_index)`` without inventing nanoseconds.

    Ties with increasing frame indexes are legitimate and preserved. Sessions
    are never mixed. An exact duplicate ``(timestamp_ns, frame_index)`` is
    rejected instead of silently deduplicated.
    """
    items = tuple(observations)
    if not items:
        return ()
    if any(type(item) is not ObservationRef for item in items):
        raise TemporalError("session_mixed")
    session_id = items[0].session_id
    if any(item.session_id != session_id for item in items):
        raise TemporalError("session_mixed")
    keys = {(item.timestamp_ns, item.frame_index) for item in items}
    if len(keys) != len(items):
        raise TemporalError("duplicate_observation")
    return tuple(sorted(items, key=lambda item: (item.timestamp_ns, item.frame_index)))


@dataclass(frozen=True, slots=True)
class Interval:
    """Known positive, half-open coverage ``[start_ns, end_ns)``."""

    start_ns: int
    end_ns: int

    def __post_init__(self) -> None:
        start = _uint63(self.start_ns, code="invalid_coverage")
        end = _uint63(self.end_ns, code="invalid_coverage")
        if end <= start:
            raise TemporalError("invalid_coverage")

    @property
    def duration_ns(self) -> int:
        return self.end_ns - self.start_ns


@dataclass(frozen=True, slots=True)
class Gap:
    """Explicit missing-information span; ``end_ns=None`` means censored."""

    start_ns: int
    end_ns: int | None
    reason: str
    censored: bool

    def __post_init__(self) -> None:
        start = _uint63(self.start_ns, code="invalid_gap")
        if type(self.reason) is not str or self.reason not in _GAP_REASONS:
            raise TemporalError("invalid_gap")
        if type(self.censored) is not bool:
            raise TemporalError("invalid_gap")
        if self.end_ns is None:
            if not self.censored:
                raise TemporalError("invalid_gap")
            return
        end = _uint63(self.end_ns, code="invalid_gap")
        if end <= start or self.censored:
            raise TemporalError("invalid_gap")

    @property
    def duration_ns(self) -> int | None:
        return None if self.end_ns is None else self.end_ns - self.start_ns


@dataclass(frozen=True, slots=True)
class CoverageReport:
    """Closed-session capture coverage with explicit gaps and censored tail.

    ``intervals`` and ``gaps`` describe capture coverage only. Inference
    coverage is never derived from capture timestamps: a consumer that actually
    processed frames declares it with ``SessionTimeline.observe_inference``.
    """

    session_id: str
    intervals: tuple[Interval, ...]
    gaps: tuple[Gap, ...]
    observations: int
    ties: int
    first_ns: int | None
    last_ns: int | None
    close_reason: str
    inference_intervals: tuple[Interval, ...] = ()
    status_counts: tuple[tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        _technical_id(self.session_id)
        if type(self.close_reason) is not str or self.close_reason not in CLOSE_REASONS:
            raise TemporalError("invalid_coverage")
        if (
            type(self.observations) is not int
            or self.observations < 0
            or type(self.ties) is not int
            or not 0 <= self.ties <= max(self.observations - 1, 0)
        ):
            raise TemporalError("invalid_coverage")

        previous_end = 0
        for interval in self.intervals:
            if type(interval) is not Interval or interval.start_ns < previous_end:
                raise TemporalError("invalid_coverage")
            previous_end = interval.end_ns

        previous_gap_end = 0
        censored = 0
        for index, gap in enumerate(self.gaps):
            if type(gap) is not Gap or gap.start_ns < previous_gap_end:
                raise TemporalError("invalid_coverage")
            if gap.end_ns is None:
                censored += 1
                if index != len(self.gaps) - 1:
                    raise TemporalError("invalid_coverage")
            else:
                previous_gap_end = gap.end_ns
        if censored > 1:
            raise TemporalError("invalid_coverage")

        seen: set[str] = set()
        total = 0
        for entry in self.status_counts:
            if (
                type(entry) is not tuple
                or len(entry) != 2
                or type(entry[0]) is not str
                or entry[0] not in OBSERVATION_STATUSES
                or entry[0] in seen
                or type(entry[1]) is not int
                or entry[1] < 0
            ):
                raise TemporalError("invalid_coverage")
            seen.add(entry[0])
            total += entry[1]
        if self.status_counts and total != self.observations:
            raise TemporalError("invalid_coverage")

        previous_inference_end = 0
        for interval in self.inference_intervals:
            if type(interval) is not Interval or interval.start_ns < previous_inference_end:
                raise TemporalError("invalid_coverage")
            previous_inference_end = interval.end_ns

        if self.observations == 0:
            if (
                self.first_ns is not None
                or self.last_ns is not None
                or self.intervals
                or self.gaps
                or self.inference_intervals
            ):
                raise TemporalError("invalid_coverage")
            return

        first = _uint63(self.first_ns, code="invalid_coverage")
        last = _uint63(self.last_ns, code="invalid_coverage")
        if first > last:
            raise TemporalError("invalid_coverage")

        # Intervals plus closed gaps must partition ``[first, last]`` without
        # overlaps or silent holes. A censored gap may only extend the tail.
        spans = [(interval.start_ns, interval.end_ns) for interval in self.intervals]
        spans += [
            (gap.start_ns, gap.end_ns)
            for gap in self.gaps
            if gap.end_ns is not None
        ]
        spans.sort()
        cursor = first
        for start, end in spans:
            if start != cursor or end > last:
                raise TemporalError("invalid_coverage")
            cursor = end
        if first < last and (not spans or cursor != last):
            raise TemporalError("invalid_coverage")
        if self.gaps and self.gaps[-1].end_ns is None:
            if self.gaps[-1].start_ns != last or self.gaps[-1].reason != self.close_reason:
                raise TemporalError("invalid_coverage")

        # Both interval lists are already ordered and non-overlapping.
        # Advance the capture cursor only once per interval: O(n + m).
        i = 0
        for interval in self.inference_intervals:
            while i < len(self.intervals) and self.intervals[i].end_ns <= interval.start_ns:
                i += 1
            if i == len(self.intervals) or not (
                self.intervals[i].start_ns <= interval.start_ns
                and interval.end_ns <= self.intervals[i].end_ns
            ):
                raise TemporalError("invalid_coverage")

    @property
    def covered_ns(self) -> int:
        """Known capture duration; ties never add fictitious time."""
        return sum(interval.duration_ns for interval in self.intervals)

    @property
    def inference_covered_ns(self) -> int:
        """Explicitly declared inference duration, never inferred from capture."""
        return sum(interval.duration_ns for interval in self.inference_intervals)

    @property
    def censored_tail(self) -> Gap | None:
        return next((gap for gap in self.gaps if gap.end_ns is None), None)


@dataclass(slots=True)
class SessionTimeline:
    """Monotonic, tie-preserving session timeline.

    A timestamp regression is not repaired with ``+1 ns``: it requires a new
    session. Closing a source records a censored tail instead of inventing an
    end. Collapsed intervals are never emitted.
    """

    clock: SessionClock
    max_gap_ns: int
    _observations: int = 0
    _ties: int = 0
    _first_ns: int | None = None
    _last_ns: int | None = None
    _last_index: int | None = None
    _start_ns: int | None = None
    _intervals: list[Interval] = field(default_factory=list)
    _gaps: list[Gap] = field(default_factory=list)
    _inference_intervals: list[Interval] = field(default_factory=list)
    _status_counts: dict[str, int] = field(default_factory=dict)
    _close_reason: str | None = None

    def __post_init__(self) -> None:
        if type(self.clock) is not SessionClock:
            raise TemporalError("invalid_profile")
        _positive(self.max_gap_ns)

    @property
    def closed(self) -> bool:
        return self._close_reason is not None

    def observe(
        self, timestamp_ns: int, frame_index: int, status: str = "observation"
    ) -> None:
        """Append one capture observation without altering its timestamp.

        ``status`` is descriptive only. Capture coverage is recorded for every
        accepted observation; inference coverage is never derived from it.
        Call :meth:`observe_inference` when frames were actually processed.
        """
        if self.closed:
            raise TemporalError("stale_session")
        if type(status) is not str or status not in OBSERVATION_STATUSES:
            raise TemporalError("invalid_status")
        timestamp = _uint63(timestamp_ns)
        index = _uint63(frame_index, code="invalid_frame_index")
        if self._last_index is not None:
            if index == self._last_index:
                raise TemporalError("duplicate_frame_index")
            if index < self._last_index:
                raise TemporalError("frame_index_regressed")

        if self._last_ns is None:
            self._first_ns = timestamp
            self._last_ns = timestamp
            self._last_index = index
            self._start_ns = timestamp
            self._observations = 1
            self._status_counts[status] = self._status_counts.get(status, 0) + 1
            return

        delta = timestamp - self._last_ns
        if delta < 0:
            raise TemporalError("session_reset_required")
        if delta == 0:
            self._ties += 1
        elif delta > self.max_gap_ns:
            self._close_interval(self._last_ns)
            self._gaps.append(Gap(self._last_ns, timestamp, "capture_gap", False))
            self._start_ns = timestamp

        self._last_ns = timestamp
        self._last_index = index
        self._observations += 1
        self._status_counts[status] = self._status_counts.get(status, 0) + 1

    def observe_inference(self, start_ns: int, end_ns: int) -> None:
        """Declare one interval where an inference actually ran.

        The interval is validated against capture coverage when the report is
        produced. This keeps capture and inference coverage separate instead of
        assuming that every captured frame was processed.
        """
        if self.closed:
            raise TemporalError("stale_session")
        self._inference_intervals.append(Interval(start_ns, end_ns))

    def _close_interval(self, end_ns: int) -> None:
        if self._start_ns is not None and end_ns > self._start_ns:
            self._intervals.append(Interval(self._start_ns, end_ns))
        self._start_ns = end_ns

    def close(self, reason: str) -> CoverageReport:
        """Finish the session and return auditable coverage.

        Repeating the same close reason is idempotent. The last known instant is
        followed by an explicit censored gap; no final duration is fabricated.
        """
        if type(reason) is not str or reason not in CLOSE_REASONS:
            raise TemporalError("invalid_gap")
        if self._close_reason is not None:
            if reason != self._close_reason:
                raise TemporalError("stale_session")
            return self.report()
        if self._last_ns is not None:
            self._close_interval(self._last_ns)
            self._gaps.append(Gap(self._last_ns, None, reason, True))
        self._close_reason = reason
        return self.report()

    def report(self) -> CoverageReport:
        if self._close_reason is None:
            raise TemporalError("invalid_coverage")
        return CoverageReport(
            self.clock.session_id,
            tuple(self._intervals),
            tuple(self._gaps),
            self._observations,
            self._ties,
            self._first_ns,
            self._last_ns,
            self._close_reason,
            tuple(
                sorted(
                    self._inference_intervals,
                    key=lambda interval: (interval.start_ns, interval.end_ns),
                )
            ),
            tuple(sorted(self._status_counts.items())),
        )

    def reset(self, new_clock: SessionClock) -> "SessionTimeline":
        """Invalidate this session and return a new timeline for a reset.

        The previous timeline stays closed and rejects further observations.
        """
        if type(new_clock) is not SessionClock:
            raise TemporalError("invalid_profile")
        if new_clock.session_id == self.clock.session_id:
            raise TemporalError("session_reset_required")
        if (
            new_clock.source_id != self.clock.source_id
            or new_clock.time_basis != self.clock.time_basis
        ):
            raise TemporalError("session_mixed")
        if not self.closed:
            self.close("reset")
        return SessionTimeline(new_clock, self.max_gap_ns)


def event_interval(start_ns: int, end_ns: int) -> Interval | None:
    """Return a positive event interval, or ``None`` when collapsed.

    A collapsed interval never emits an event. A negative span is invalid.
    """
    start = _uint63(start_ns, code="invalid_coverage")
    end = _uint63(end_ns, code="invalid_coverage")
    if end < start:
        raise TemporalError("invalid_coverage")
    if end == start:
        return None
    return Interval(start, end)


def emits_event(status: str) -> bool:
    """Only an explicit ``event`` status may emit an observable event."""
    if type(status) is not str or status not in OBSERVATION_STATUSES:
        raise TemporalError("invalid_status")
    return status == "event"


__all__ = [
    "CLOSE_REASONS",
    "CoverageReport",
    "Gap",
    "Interval",
    "MAX_NS",
    "NS_PER_SECOND",
    "OBSERVATION_STATUSES",
    "ObservationRef",
    "SessionClock",
    "SessionTimeline",
    "TEMPORAL_PROFILE_VERSION",
    "TIME_BASES",
    "TIME_QUALITIES",
    "TemporalError",
    "backend_wall_clock_ns",
    "emits_event",
    "event_interval",
    "from_decimal_string",
    "ns_from_fraction",
    "ns_from_seconds",
    "require_profile_version",
    "stable_order",
    "to_decimal_string",
]
