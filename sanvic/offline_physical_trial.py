"""One-way diagnostic join of frozen references and offline physical outputs."""

from bisect import bisect_left
from collections.abc import Iterable
from dataclasses import dataclass

from .offline_crossing import CrossingDecision
from .offline_crossing_evaluation import Emission, Metrics, Span, Trial, evaluate_windows
from .offline_crossing_uncertainty import DelaySensitivity, delay_sensitivity
from .offline_physical_decision import PhysicalDecision, _flatten_blocks_lab
from .temporal import CLOSE_REASONS, MAX_NS, Interval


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


def _check_times(times: tuple[int, ...], window: Span, limit: int) -> None:
    if (type(times) is not tuple or not 1 <= len(times) <= limit
            or any(type(t) is not int or not 0 <= t < window.end_ns for t in times)
            or times[0] != 0 or any(b <= a for a, b in zip(times, times[1:]))):
        raise ValueError('Invalid physical schedule')


def _trial(plan: Trial, run: PhysicalRun, expected: tuple[int, ...] | None) -> Trial:
    times, decision = run.expected_ns, run.decision
    if expected is None:
        _check_times(times, plan.window, 256)
    elif (type(times) is not tuple or len(times) != len(expected)
          or any(type(t) is not int or t != e for t, e in zip(times, expected))):
        raise ValueError('Run differs from the declared schedule')
    if (type(decision) is not PhysicalDecision or type(decision.complete) is not bool
            or type(decision.observations) is not int or type(decision.abstentions) is not int
            or not 0 <= decision.abstentions <= decision.observations <= len(times)
            or (decision.complete and decision.observations != len(times))
            or type(decision.verified_coverage) is not tuple
            or len(decision.verified_coverage) > decision.observations // 2):
        raise ValueError('Invalid physical output or schedule')
    def contains(t: int) -> bool:
        # Search only the observed prefix, without allocating a set of all ticks.
        i = bisect_left(times, t, 0, decision.observations)
        return i < decision.observations and times[i] == t

    coverage = []
    previous_end = -1
    for span in decision.verified_coverage:
        if (type(span) is not Interval or span.start_ns <= previous_end
                or not contains(span.start_ns) or not contains(span.end_ns)):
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
    return _assess(plans, predictions, tolerance_ns, None)


@dataclass(frozen=True, slots=True)
class BlockPlan:
    trial: Trial
    expected_blocks: tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class BlockAssessment:
    assessment: PhysicalAssessment
    outcomes: dict[str, dict[str, int]]


def assess_physical_blocks_lab(
    plans: Iterable[BlockPlan], predictions: Iterable[PhysicalRun], *, tolerance_ns: int,
) -> BlockAssessment:
    """One frozen schedule and one verdict per session, regardless of block cuts."""
    outcomes = {label: {} for label in ('positive', 'negative', 'ambiguous')}
    assessment = _assess(plans, predictions, tolerance_ns, outcomes)
    return BlockAssessment(assessment, outcomes)


def _outcome(decision: PhysicalDecision) -> str:
    reason = decision.reason
    if type(reason) is not str:
        raise ValueError('Invalid physical reason')
    if not decision.complete:
        if reason in CLOSE_REASONS - {'source_closed'} or reason in (
                'source_failed', 'extra_observation', 'observation_mismatch', 'count_mismatch'):
            return 'incomplete'
    elif decision.candidate is not None:
        return 'candidate'
    elif decision.abstentions:
        if reason == 'calibration_missing' and (
                decision.abstentions != decision.observations or decision.verified_coverage):
            raise ValueError('Coverage without calibration')
        if reason in ('calibration_missing', 'evidence_incomplete'):
            return reason
    elif reason in ('multiple_candidates', 'no_candidate'):
        return reason
    raise ValueError('Inconsistent physical reason')


def _assess(
    plans: Iterable[Trial] | Iterable[BlockPlan], predictions: Iterable[PhysicalRun],
    tolerance_ns: int, outcomes: dict[str, dict[str, int]] | None,
) -> PhysicalAssessment:
    if type(tolerance_ns) is not int or not 0 <= tolerance_ns <= MAX_NS:
        raise ValueError('Invalid tolerance')
    missing = incomplete = abstaining = abstentions = 0

    def trials():
        nonlocal missing, incomplete, abstaining, abstentions
        source = iter(predictions)
        exhausted = object()
        row = next(source, exhausted)
        previous = None
        for entry in plans:
            expected = None
            if outcomes is not None:
                if type(entry) is not BlockPlan or type(entry.trial) is not Trial:
                    raise ValueError('Expected block plan')
                plan = entry.trial
                expected = _flatten_blocks_lab(entry.expected_blocks)
                _check_times(expected, plan.window, 4096)
            else:
                plan = entry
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
                if outcomes is not None:
                    counts = outcomes[plan.label]
                    counts['missing'] = counts.get('missing', 0) + 1
                yield plan
                continue
            trial = _trial(plan, row, expected)
            if outcomes is not None:
                counts = outcomes[plan.label]
                state = _outcome(row.decision)
                counts[state] = counts.get(state, 0) + 1
            incomplete += not row.decision.complete
            abstaining += row.decision.abstentions > 0
            abstentions += row.decision.abstentions
            yield trial
            row = next(source, exhausted)
        if previous is None or row is not exhausted:
            raise ValueError('Empty plan or unmatched physical runs')

    total, groups = evaluate_windows(trials(), tolerance_ns=tolerance_ns)
    return PhysicalAssessment(total, groups, missing, incomplete, abstaining, abstentions)
