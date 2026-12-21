"""One-way diagnostic join of frozen references and offline physical outputs."""

from collections.abc import Iterable
from dataclasses import dataclass

from .offline_crossing import CrossingDecision
from .offline_crossing_evaluation import Emission, Metrics, Span, Trial, evaluate_windows
from .offline_crossing_uncertainty import DelaySensitivity, delay_sensitivity
from .offline_physical_decision import PhysicalDecision
from .temporal import MAX_NS, Interval


@dataclass(frozen=True, slots=True)
class PhysicalRun:
    """Trusted prediction with provenance recorded before seeing references."""

    session: str
    expected_ns: tuple[int, ...]
    decision: PhysicalDecision


@dataclass(frozen=True, slots=True)
class PhysicalAssessment:
    total: Metrics
    by_group: dict[str, Metrics]
    missing_sessions: int
    incomplete_sessions: int
    abstaining_sessions: int
    abstaining_observations: int

    def delay_by_group(self, *, percentile: int) -> DelaySensitivity:
        """Compare pooled and leave-one-group-out delays, retaining omissions."""
        return delay_sensitivity(self.by_group, percentile=percentile)


def _trial(plan: Trial, run: PhysicalRun) -> Trial:
    times, decision = run.expected_ns, run.decision
    if (type(times) is not tuple or not 1 <= len(times) <= 256
            or any(type(t) is not int or not 0 <= t < plan.window.end_ns for t in times)
            or times[0] != 0 or any(b <= a for a, b in zip(times, times[1:]))
            or type(decision) is not PhysicalDecision or type(decision.complete) is not bool
            or type(decision.observations) is not int or type(decision.abstentions) is not int
            or not 0 <= decision.abstentions <= decision.observations <= len(times)
            or (decision.complete and decision.observations != len(times))
            or type(decision.verified_coverage) is not tuple
            or len(decision.verified_coverage) > decision.observations // 2):
        raise ValueError('Invalid physical output or schedule')
    observed = set(times[:decision.observations])
    coverage = []
    previous_end = -1
    for span in decision.verified_coverage:
        if (type(span) is not Interval or span.start_ns <= previous_end
                or span.start_ns not in observed or span.end_ns not in observed):
            raise ValueError('Invalid coverage or unobserved endpoint')
        previous_end = span.end_ns
        # The producer stores pairs of sample timestamps. Include the
        # observed right tick like replay_trial, never the censored tail.
        if plan.label != 'ambiguous':
            coverage.append(Span(span.start_ns, span.end_ns+1))

    event = decision.candidate
    emissions = ()
    if event is not None:
        if (not decision.complete or decision.abstentions
                or decision.reason != 'physical_candidate_offline'
                or type(event) is not CrossingDecision or event.kind != 'event'
                or type(event.interval) is not Interval
                or type(event.evidence_frame_indexes) is not tuple
                or len(event.evidence_frame_indexes) != 3):
            raise ValueError('Invalid physical candidate')
        i, j, k = event.evidence_frame_indexes
        if (any(type(idx) is not int for idx in (i, j, k)) or not 0 <= i < j < k < len(times)
                or times[i] != event.interval.start_ns or times[k] != event.interval.end_ns):
            raise ValueError('Inconsistent crossing bracket')
        emissions = (Emission(times[i], times[k], event.direction),)
    elif decision.reason == 'physical_candidate_offline':
        raise ValueError('Missing physical candidate')
    return Trial(plan.session, plan.group, plan.window, plan.label, tuple(coverage),
                 emissions, plan.reference)


def assess_physical(
    plans: Iterable[Trial], predictions: Iterable[PhysicalRun], *, tolerance_ns: int,
) -> PhysicalAssessment:
    """Ordered left join, one predeclared single-crossing window per session.

    Missing outputs stay in the denominator. Extra, duplicate or reordered
    predictions are errors. No prediction is generated here. Coverage and
    event delay use video ticks, not inference or notification latency.
    """
    if type(tolerance_ns) is not int or not 0 <= tolerance_ns <= MAX_NS:
        raise ValueError('Invalid tolerance')
    missing = incomplete = abstaining = abstentions = 0

    def trials():
        nonlocal missing, incomplete, abstaining, abstentions
        source = iter(predictions)
        exhausted = object()
        row = next(source, exhausted)
        previous = None
        for plan in plans:
            if (type(plan) is not Trial or plan.coverage or plan.emissions
                    or plan.window.start_ns != 0
                    or (previous is not None and plan.session <= previous)):
                raise ValueError('Expected ordered unscored sessions')
            previous = plan.session
            if row is not exhausted and (type(row) is not PhysicalRun
                                         or type(row.session) is not str
                                         or row.session < plan.session):
                raise ValueError('Unexpected or unordered physical run')
            if row is exhausted or row.session != plan.session:
                missing += 1
                yield plan
                continue
            trial = _trial(plan, row)
            incomplete += not row.decision.complete
            abstaining += row.decision.abstentions > 0
            abstentions += row.decision.abstentions
            yield trial
            row = next(source, exhausted)
        if previous is None or row is not exhausted:
            raise ValueError('Empty plan or unmatched physical runs')

    total, groups = evaluate_windows(trials(), tolerance_ns=tolerance_ns)
    return PhysicalAssessment(total, groups, missing, incomplete, abstaining, abstentions)
