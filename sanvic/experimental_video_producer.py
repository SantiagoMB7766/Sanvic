"""Synthetic-only preparation of the bounded experimental crossing producer."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .offline_crossing import CrossingDecision, OfflineCrossing
from .temporal import CLOSE_REASONS, Interval, ObservationRef, SessionClock


@dataclass(frozen=True, slots=True)
class DemoObservation:
    ref: ObservationRef
    bounds: tuple[float, float] | None
    continuous: bool
    contact_verified: bool
    status: Literal['observation', 'skipped', 'abstain']


@dataclass(frozen=True, slots=True)
class DemoTraceRow:
    ref: ObservationRef
    input_status: str
    decision: CrossingDecision


@dataclass(frozen=True, slots=True)
class DemoResult:
    trace: tuple[DemoTraceRow, ...]
    geometry_coverage: tuple[Interval, ...]
    event: CrossingDecision | None
    complete: bool
    reason: str


def evaluate_synthetic_demo(
    clock: SessionClock, observations: Iterable[DemoObservation], *,
    expected_observations: int, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str,
) -> DemoResult:
    """Prepare A/B/C vectors; never read a video or send HTTP.

    All geometry is supplied by a synthetic generator. Coverage describes
    only adjacent trusted geometry, not capture/inference or a physical
    reference. The tail after the last sample remains unknown. An eligible
    event requires an exhausted, complete, clean session with one candidate.
    No result from a malformed input is eligible for projection.
    """
    if (type(clock) is not SessionClock or clock.time_basis != 'synthetic'
            or clock.time_quality != 'generated'
            or type(expected_observations) is not int
            or not 1 <= expected_observations <= 256
            or type(close_reason) is not str or close_reason not in CLOSE_REASONS):
        raise ValueError('Invalid synthetic demo profile')
    model = OfflineCrossing(clock.session_id, margin=margin,
                            max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns)
    trace: list[DemoTraceRow] = []
    coverage: list[Interval] = []
    candidates: list[CrossingDecision] = []
    previous: ObservationRef | None = None
    previous_trusted = False
    interrupted = False
    failure: str | None = None
    try:
        source = iter(observations)
        while True:
            try:
                row = next(source)
            except StopIteration:
                break
            except Exception:
                failure = 'source_iteration_failed'
                break
            if len(trace) == expected_observations:
                failure = 'source_count_exceeded'
                break
            if (type(row) is not DemoObservation or type(row.ref) is not ObservationRef
                    or type(row.continuous) is not bool or type(row.contact_verified) is not bool
                    or row.status not in ('observation', 'skipped', 'abstain')):
                raise ValueError('Invalid synthetic observation')
            ref, bounds = row.ref, row.bounds
            if (ref.session_id != clock.session_id
                    or (previous is None and (ref.timestamp_ns != 0 or ref.frame_index != 0))
                    or (previous is not None and (ref.timestamp_ns < previous.timestamp_ns
                        or ref.frame_index <= previous.frame_index))):
                failure = 'session_reset_required'
                break
            if bounds is not None and (type(bounds) is not tuple or len(bounds) != 2
                    or any(type(v) not in (int, float) for v in bounds)
                    or not -1 <= bounds[0] <= bounds[1] <= 1):
                raise ValueError('Invalid normalized occupied bounds')
            if row.status != 'observation' and (bounds is not None or row.continuous
                                                or row.contact_verified):
                raise ValueError('Non-observation cannot attest geometry')
            adjacent = previous is None or (
                ref.frame_index == previous.frame_index + 1
                and 0 < ref.timestamp_ns - previous.timestamp_ns <= max_gap_ns)
            trusted = (row.status == 'observation' and row.continuous and bounds is not None
                       and (not bounds[0] <= 0 <= bounds[1] or row.contact_verified)
                       and adjacent)
            decision = model.update(ref, bounds, continuous=trusted)
            if previous is not None and previous_trusted and trusted:
                start, end = previous.timestamp_ns, ref.timestamp_ns
                if coverage and coverage[-1].end_ns == start:
                    coverage[-1] = Interval(coverage[-1].start_ns, end)
                else:
                    coverage.append(Interval(start, end))
            if decision.kind == 'event':
                candidates.append(decision)
            interrupted |= not trusted or decision.kind == 'abstain'
            trace.append(DemoTraceRow(ref, row.status, decision))
            previous, previous_trusted = ref, trusted
    finally:
        model.close()
    complete = (failure is None and len(trace) == expected_observations
                and close_reason == 'source_closed')
    reason = (failure or (close_reason if close_reason != 'source_closed' else None)
              or ('source_count_mismatch' if not complete else None)
              or ('interrupted_geometry' if interrupted else None)
              or ('multiple_candidates' if len(candidates) > 1 else None)
              or ('no_candidate' if not candidates else 'one_candidate'))
    event = candidates[0] if reason == 'one_candidate' else None
    return DemoResult(tuple(trace), tuple(coverage), event, complete, reason)
