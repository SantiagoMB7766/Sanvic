"""Offline physical evidence gate; no capture, persistence or wire event."""

from asyncio import CancelledError
from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite, nextafter

from .offline_crossing import CrossingDecision, OfflineCrossing
from .temporal import CLOSE_REASONS, MAX_NS, Interval, ObservationRef, SessionClock


def _finite_number(value: object) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class FootprintEnvelope:
    """Uncertainty bounds on extrema of one connected physical footprint.

    Distances are signed millimetres along a calibrated plane normal.
    Caller must establish the bounds independently of image silhouettes.
    Outer interval is [lo_min, hi_max]; guaranteed projection is
    [lo_max, hi_min] if nonempty. These are not probabilistic intervals.
    """

    lo_min: float
    lo_max: float
    hi_min: float
    hi_max: float

    def __post_init__(self) -> None:
        a, b, c, d = self.lo_min, self.lo_max, self.hi_min, self.hi_max
        if (any(not _finite_number(v) for v in (a, b, c, d))
                or not a <= b <= d or not a <= c <= d):
            raise ValueError('Invalid footprint envelope')

    def conservative_bounds(self, scale_mm: float) -> tuple[float, float] | None:
        a, b, c, d = self.lo_min, self.lo_max, self.hi_min, self.hi_max
        if not _finite_number(scale_mm) or scale_mm <= 0:
            raise ValueError('Invalid physical scale')
        if not -scale_mm <= a <= d <= scale_mm:
            raise ValueError('Footprint outside calibrated extent')
        if a > 0 or d < 0:
            lo = max(-1., nextafter(a / scale_mm, -1.))
            hi = min(1., nextafter(d / scale_mm, 1.))
            # Outward rounding may reach zero; never manufacture contact.
            return (lo, hi) if lo > 0 or hi < 0 else None
        # Never treat possible contact in the outer envelope as observed contact.
        if b <= 0 <= c:
            return nextafter(b / scale_mm, 0.), nextafter(c / scale_mm, 0.)
        return None


@dataclass(frozen=True, slots=True)
class PhysicalObservation:
    ref: ObservationRef
    footprint: FootprintEnvelope | None
    support_verified: bool
    continuous: bool
    # Positive claim by a separate evidence provider, not an image score.
    footprint_verified: bool


@dataclass(frozen=True, slots=True)
class PhysicalDecision:
    candidate: CrossingDecision | None
    complete: bool
    reason: str
    observations: int
    abstentions: int
    verified_coverage: tuple[Interval, ...]


def evaluate_physical_evidence(
    clock: SessionClock, observations: Iterable[PhysicalObservation], *,
    expected_ns: tuple[int, ...], scale_mm: float | None,
    calibration_id: str | None, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str,
) -> PhysicalDecision:
    """Prepare an offline decision from externally verified physical evidence.

    A calibration ID is a provenance claim, not validation of the calibration.
    The caller must establish plane, scale, support, footprint and identity.
    Missing evidence never becomes a negative observation. No event is
    serializable here; this is not the synthetic producer or an adapter.
    """
    return _evaluate_physical_evidence(
        clock, observations, expected_ns=expected_ns, scale_mm=scale_mm,
        calibration_id=calibration_id, margin=margin, max_gap_ns=max_gap_ns,
        max_crossing_ns=max_crossing_ns, close_reason=close_reason, limit=256,
    )


# 910 s at 30 Hz needs 27,300 timestamps. Keep one bounded global clock.
_LONG_BLOCKS = 128


def _flatten_blocks_lab(
    expected_blocks: tuple[tuple[int, ...], ...], *, limit: int = 16,
) -> tuple[int, ...]:
    if (type(expected_blocks) is not tuple or not 1 <= len(expected_blocks) <= limit
            or any(type(block) is not tuple or not 1 <= len(block) <= 256
                   for block in expected_blocks)):
        raise ValueError('Invalid lab observation blocks')
    return tuple(t for block in expected_blocks for t in block)


def evaluate_physical_evidence_blocks_lab(
    clock: SessionClock, observations: Iterable[PhysicalObservation], *,
    expected_blocks: tuple[tuple[int, ...], ...], scale_mm: float | None,
    calibration_id: str | None, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str,
) -> PhysicalDecision:
    """Isolated lab composition; blocks are transport, not new sessions.

    At most sixteen blocks of 256 scheduled timestamps. One global origin,
    index and decision; no reset at a block boundary. Metadata only, with
    a bounded schedule and coverage report; never retains image frames.
    The existing single-block API and evaluation/wire contracts are
    unchanged. Source closure and physical claims still require evidence.
    """
    return _evaluate_physical_evidence(
        clock, observations, expected_ns=_flatten_blocks_lab(expected_blocks), scale_mm=scale_mm,
        calibration_id=calibration_id, margin=margin, max_gap_ns=max_gap_ns,
        max_crossing_ns=max_crossing_ns, close_reason=close_reason, limit=4096,
    )


def evaluate_physical_evidence_long_lab(
    clock: SessionClock, observations: Iterable[PhysicalObservation], *,
    expected_blocks: tuple[tuple[int, ...], ...], scale_mm: float | None,
    calibration_id: str | None, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str,
) -> PhysicalDecision:
    """One offline verdict for up to 128 blocks, with no reset or resampling."""
    return _evaluate_physical_evidence(
        clock, observations, expected_ns=_flatten_blocks_lab(expected_blocks, limit=_LONG_BLOCKS), scale_mm=scale_mm,
        calibration_id=calibration_id, margin=margin, max_gap_ns=max_gap_ns,
        max_crossing_ns=max_crossing_ns, close_reason=close_reason, limit=_LONG_BLOCKS * 256,
    )


def _evaluate_physical_evidence(
    clock: SessionClock, observations: Iterable[PhysicalObservation], *,
    expected_ns: tuple[int, ...], scale_mm: float | None,
    calibration_id: str | None, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str, limit: int,
) -> PhysicalDecision:
    if (type(clock) is not SessionClock or clock.time_basis != 'video_position'
            or clock.time_quality != 'reported'
            or type(expected_ns) is not tuple or not 1 <= len(expected_ns) <= limit
            or any(type(t) is not int or not 0 <= t <= MAX_NS for t in expected_ns)
            or expected_ns[0] != 0
            or any(b <= a for a, b in zip(expected_ns, expected_ns[1:]))
            or type(close_reason) is not str or close_reason not in CLOSE_REASONS
            or (scale_mm is None) != (calibration_id is None)):
        raise ValueError('Invalid physical evidence profile')
    calibrated = scale_mm is not None
    if calibrated:
        if not _finite_number(scale_mm) or scale_mm <= 0:
            raise ValueError('Invalid physical scale')
        ObservationRef(calibration_id, 0, 0)
    model = OfflineCrossing(clock.session_id, margin=margin,
                            max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns)
    count = abstentions = candidates = 0
    candidate = None
    previous_trusted = False
    coverage: list[Interval] = []
    failure = None
    source = iter(observations)
    cancellation = None
    try:
        while True:
            try:
                row = next(source)
            except StopIteration:
                break
            except Exception:
                failure = 'source_failed'
                break
            if count == len(expected_ns):
                failure = 'extra_observation'
                break
            if (type(row) is not PhysicalObservation or type(row.ref) is not ObservationRef
                    or any(type(v) is not bool for v in (row.support_verified,
                           row.continuous, row.footprint_verified))
                    or (row.footprint is not None and type(row.footprint) is not FootprintEnvelope)):
                raise ValueError('Invalid physical observation')
            ref = row.ref
            if (ref.session_id != clock.session_id or ref.frame_index != count
                    or ref.timestamp_ns != expected_ns[count]):
                failure = 'observation_mismatch'
                break
            adjacent = count == 0 or ref.timestamp_ns - expected_ns[count-1] <= max_gap_ns
            bounds = None
            if calibrated and row.footprint is not None and row.footprint_verified:
                bounds = row.footprint.conservative_bounds(scale_mm)
            trusted = (bounds is not None and row.support_verified and row.continuous and adjacent)
            decision = model.update(ref, bounds, continuous=trusted)
            abstentions += not trusted or decision.kind == 'abstain'
            if count and previous_trusted and trusted:
                start, end = expected_ns[count-1], ref.timestamp_ns
                if coverage and coverage[-1].end_ns == start:
                    coverage[-1] = Interval(coverage[-1].start_ns, end)
                else:
                    coverage.append(Interval(start, end))
            if decision.kind == 'event':
                candidates += 1
                candidate = decision if candidates == 1 else None
            previous_trusted = trusted
            count += 1
    except CancelledError as exc:
        cancellation = exc
        raise
    finally:
        try:
            model.close()
            close = getattr(source, 'close', None)
            if close is not None:
                close()
        except Exception as cleanup:
            # A caller handling ordinary source errors must not accidentally
            # swallow a task cancellation because cleanup also failed.
            if cancellation is not None:
                raise cancellation from cleanup
            raise
    complete = failure is None and count == len(expected_ns) and close_reason == 'source_closed'
    reason = (failure or (close_reason if close_reason != 'source_closed' else None)
              or ('count_mismatch' if not complete else None)
              or ('calibration_missing' if not calibrated else None)
              or ('evidence_incomplete' if abstentions else None)
              or ('multiple_candidates' if candidates > 1 else None)
              or ('no_candidate' if not candidates else 'physical_candidate_offline'))
    return PhysicalDecision(candidate if reason == 'physical_candidate_offline' else None,
                            complete, reason, count, abstentions, tuple(coverage))
