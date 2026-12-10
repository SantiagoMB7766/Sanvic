"""Experimental offline crossing of one observed inanimate object.

Caller supplies consecutive observations of verified geometry and continuity.
No detector association, interpolation, runtime alerts or wire contract.
"""

from dataclasses import dataclass
from typing import Literal

from .temporal import MAX_NS, Interval, ObservationRef


@dataclass(frozen=True, slots=True)
class CrossingDecision:
    kind: Literal["observation", "abstain", "event"]
    reason: str
    interval: Interval | None = None
    direction: int | None = None


class OfflineCrossing:
    """Constant-space conservative crossing candidate, local to one session.

    Bounds are signed, normalized occupied extents along the boundary normal,
    NOT a confidence interval or a detector box automatically certified as
    geometry. The caller must attest continuity and trustworthy visibility
    (including static camera, same object, no occlusion or ambiguous match).
    A false continuity flag means unknown, not a negative observation.
    """

    def __init__(
        self, session_id: str, *, margin: float, max_gap_ns: int,
        max_crossing_ns: int,
    ) -> None:
        ObservationRef(session_id, 0, 0)
        if (
            type(margin) not in (int, float) or not 0 <= margin < 1
            or type(max_gap_ns) is not int or not 0 < max_gap_ns <= MAX_NS
            or type(max_crossing_ns) is not int or not 0 < max_crossing_ns <= MAX_NS
        ):
            raise ValueError("Invalid experimental crossing parameters")
        self.session_id = session_id
        self.margin = margin
        self.max_gap_ns = max_gap_ns
        self.max_crossing_ns = max_crossing_ns
        self._previous: ObservationRef | None = None
        self._side = 0
        self._anchor_ns: int | None = None
        self._touch_ns: int | None = None
        self._closed = False

    def _anchor(self, side: int = 0, timestamp_ns: int | None = None) -> None:
        self._side, self._anchor_ns, self._touch_ns = side, timestamp_ns, None

    def update(
        self, ref: ObservationRef, bounds: tuple[float, float] | None,
        *, continuous: bool,
    ) -> CrossingDecision:
        if self._closed:
            raise RuntimeError("Crossing session closed")
        if type(ref) is not ObservationRef or type(continuous) is not bool:
            raise ValueError("Invalid observation")
        if bounds is not None and (
            type(bounds) is not tuple or len(bounds) != 2
            or any(type(v) not in (int, float) for v in bounds)
            or not -1 <= bounds[0] <= bounds[1] <= 1
        ):
            raise ValueError("Invalid normalized occupied bounds")
        previous = self._previous
        if ref.session_id != self.session_id or (
            previous is not None and (
                ref.frame_index <= previous.frame_index
                or ref.timestamp_ns < previous.timestamp_ns
            )
        ):
            self.close()
            raise ValueError("New session required after identity/order violation")

        now = ref.timestamp_ns
        gap = previous is not None and (
            ref.frame_index != previous.frame_index + 1
            or now - previous.timestamp_ns > self.max_gap_ns
        )
        self._previous = ref
        if not continuous or bounds is None:
            self._anchor()
            return CrossingDecision("abstain", "unknown_geometry_or_association")

        lo, hi = bounds
        side = -1 if hi < -self.margin else 1 if lo > self.margin else 0
        if gap:
            self._anchor(side, now if side else None)
            return CrossingDecision("abstain", "observation_gap")

        anchor = self._anchor_ns
        if anchor is None:
            if side:
                self._anchor(side, now)
                return CrossingDecision("observation", "anchored")
            return CrossingDecision("abstain", "no_confirmed_side")

        if side == self._side:
            self._anchor(side, now)
            return CrossingDecision("observation", "same_side")

        if now - anchor > self.max_crossing_ns:
            self._anchor(side, now if side else None)
            return CrossingDecision("abstain", "crossing_window_exceeded")

        if not side:
            if lo <= 0 <= hi and anchor < now and self._touch_ns is None:
                self._touch_ns = now
            return CrossingDecision("observation", "boundary_candidate")

        # Opposite side. A jump, an uncertain band without visible contact, or
        # a timestamp tie is insufficient. Report the observation bracket,
        # not an interpolated crossing instant.
        touch = self._touch_ns
        direction = side
        self._anchor(side, now)
        if touch is None or not anchor < touch < now:
            return CrossingDecision("abstain", "no_ordered_boundary_evidence")
        return CrossingDecision("event", "observed_crossing_candidate",
                                Interval(anchor, now), direction)

    def close(self) -> CrossingDecision:
        """Reset/cancellation/EOF never complete a pending crossing."""
        self._anchor()
        self._previous = None
        self._closed = True
        return CrossingDecision("abstain", "session_closed")
