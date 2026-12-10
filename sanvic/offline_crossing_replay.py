"""Replay explicitly trusted object geometry into the offline crossing evaluator."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .offline_crossing import OfflineCrossing
from .offline_crossing_evaluation import Emission, Reference, Span, Trial
from .temporal import ObservationRef


@dataclass(frozen=True, slots=True)
class GeometryObservation:
    ref: ObservationRef
    bounds: tuple[float, float] | None
    continuous: bool


def replay_trial(
    session: str, group: str, window: Span,
    label: Literal["positive", "negative", "ambiguous"],
    observations: Iterable[GeometryObservation], *, reference: Reference | None,
    margin: float, max_gap_ns: int, max_crossing_ns: int,
) -> Trial:
    """Replay one independently labeled window, without inferring geometry.

    Coverage is the union of intervals between consecutive trusted samples
    with strictly increasing timestamps and an allowed gap. Include the last
    observed nanosecond as a discrete tick; never extrapolate at either end.
    Caller must independently establish object continuity/visibility and
    reference labels. An ambiguous reference retains emissions for auditing
    but never receives known coverage. No frames or per-frame decisions kept.
    """
    Trial(session, group, window, label, (), (), reference)
    model = OfflineCrossing(session, margin=margin, max_gap_ns=max_gap_ns,
                            max_crossing_ns=max_crossing_ns)
    coverage: list[Span] = []
    emissions: list[Emission] = []
    previous: ObservationRef | None = None
    previous_valid = False
    try:
        for row in observations:
            if (type(row) is not GeometryObservation or type(row.ref) is not ObservationRef
                    or type(row.continuous) is not bool):
                raise ValueError("Invalid geometry observation")
            ref = row.ref
            if not window.start_ns <= ref.timestamp_ns < window.end_ns:
                raise ValueError("Observation outside window")
            # Equal times cannot certify the interval between samples. Break
            # the crossing state as well, even when the frame index advances.
            tie = previous is not None and ref.timestamp_ns == previous.timestamp_ns
            trusted = row.continuous and row.bounds is not None and not tie
            decision = model.update(ref, row.bounds, continuous=trusted)
            if (label != "ambiguous" and previous is not None and previous_valid and trusted
                    and ref.frame_index == previous.frame_index + 1
                    and 0 < ref.timestamp_ns - previous.timestamp_ns <= max_gap_ns):
                start, end = previous.timestamp_ns, ref.timestamp_ns + 1
                if coverage and start <= coverage[-1].end_ns:
                    coverage[-1] = Span(coverage[-1].start_ns, end)
                else:
                    coverage.append(Span(start, end))
            if decision.kind == "event":
                assert decision.interval is not None and decision.direction is not None
                emissions.append(Emission(decision.interval.start_ns, decision.interval.end_ns,
                                          decision.direction))
            previous, previous_valid = ref, trusted
    finally:
        model.close()
    return Trial(session, group, window, label, tuple(coverage), tuple(emissions), reference)
