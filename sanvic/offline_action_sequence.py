"""Bounded offline composition of observed action labels, not object identity."""

from dataclasses import dataclass

from .action_producer import ActionCandidate
from .offline_action_time import ActionRun, ConfirmedAction
from .temporal import MAX_NS, Interval, ObservationRef


@dataclass(frozen=True, slots=True)
class LiftPlaceSequence:
    lift: ActionCandidate
    place: ActionCandidate

    @property
    def span(self) -> Interval:
        return Interval(self.lift.interval.start_ns, self.place.interval.end_ns)


def _validate(candidate: ActionCandidate) -> None:
    if (type(candidate) is not ActionCandidate or type(candidate.block_index) is not int
            or not 0 <= candidate.block_index <= MAX_NS or type(candidate.interval) is not Interval
            or type(candidate.run) is not ActionRun or type(candidate.run.action) is not ConfirmedAction):
        raise ValueError('Invalid action candidate')
    run = candidate.run
    action = run.action
    refs = (action.first, action.confirmation, run.last)
    if (any(type(ref) is not ObservationRef for ref in refs)
            or type(action.label) is not int or action.label not in (0, 1)
            or run.reason not in ('change', 'uncertain')
            or type(run.observations) is not int or run.observations < 2):
        raise ValueError('Invalid closed action')
    first, confirmation, last = refs
    if (first.session_id != confirmation.session_id or first.session_id != last.session_id
            or not first.frame_index < confirmation.frame_index <= last.frame_index
            or not candidate.interval.start_ns == first.timestamp_ns < confirmation.timestamp_ns
            <= last.timestamp_ns < candidate.interval.end_ns):
        raise ValueError('Inconsistent action evidence')


class LiftPlaceComposer:
    """One clip; retain at most one previous lift, never infer missing actions.

    Supply all completed candidates in producer order, with every interruption
    reported via interrupt() even if it did not produce an abstention record.
    For a positive gap, bridge must be independently supported contiguous
    observation coverage of exactly the intervening interval. This is not a
    claim that the two actions involve the same person or object.
    """

    def __init__(self, max_gap_ns: int) -> None:
        if type(max_gap_ns) is not int or not 0 <= max_gap_ns <= MAX_NS:
            raise ValueError('Invalid sequence gap')
        self._max_gap_ns = max_gap_ns
        self._lift: ActionCandidate | None = None
        self._session: str | None = None
        self._last_end: int | None = None
        self._last_block: int | None = None

    def interrupt(self) -> None:
        """Discard continuity but never rewind the clip watermark."""
        self._lift = None

    def update(self, candidate: ActionCandidate, *, bridge: Interval | None = None) -> LiftPlaceSequence | None:
        try:
            _validate(candidate)
            if bridge is not None and type(bridge) is not Interval:
                raise ValueError('Invalid bridge coverage')
            session = candidate.run.action.first.session_id
            start, end = candidate.interval.start_ns, candidate.interval.end_ns
            if (self._session is not None and session != self._session
                    or self._last_end is not None and start < self._last_end
                    or self._last_block is not None and candidate.block_index < self._last_block):
                raise ValueError('Mixed or nonmonotonic sequence evidence')
            if bridge is not None and (self._last_end is None or bridge.start_ns != self._last_end
                                       or bridge.end_ns != start or candidate.block_index != self._last_block):
                raise ValueError('Bridge does not match consecutive same-block actions')
        except ValueError:
            self.interrupt()
            raise
        previous = self._lift
        self._session, self._last_end, self._last_block = session, end, candidate.block_index
        self._lift = candidate if candidate.run.action.label == 0 else None
        if previous is None or candidate.run.action.label != 1 or previous.block_index != candidate.block_index:
            return None
        gap = start - previous.interval.end_ns
        if gap > self._max_gap_ns or (gap > 0 and bridge is None):
            return None
        return LiftPlaceSequence(previous, candidate)
