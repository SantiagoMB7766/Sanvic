"""Paired offline action evaluation on the same independent reference clock."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from .offline_action_evaluation import (
    ActionReport, ActionTrial, _Coverage, _match, _ReportAccumulator, _threshold,
    evaluate_action_trial, partition_action_trial,
)
from .offline_action_negative import NegativeExposure, evaluate_negative_exposure


@dataclass(frozen=True, slots=True)
class PairedReviewedCoverage:
    both_ns: int
    baseline_only_ns: int
    candidate_only_ns: int
    neither_ns: int


@dataclass(frozen=True, slots=True)
class ActionPairReport:
    baseline: ActionReport
    candidate: ActionReport
    baseline_negative: NegativeExposure
    candidate_negative: NegativeExposure
    reviewed_coverage: PairedReviewedCoverage


@dataclass(frozen=True, slots=True)
class ActionComparison:
    total: ActionPairReport
    by_group: dict[str, ActionPairReport]
    session_count: int
    iou_numerator: int
    iou_denominator: int
    max_transition_gap_ns: int


def _index(trials: tuple[ActionTrial, ...]) -> dict[str, ActionTrial]:
    if type(trials) is not tuple or not trials:
        raise ValueError("Expected a nonempty tuple of original trials")
    result: dict[str, ActionTrial] = {}
    for trial in trials:
        if type(trial) is not ActionTrial or trial.session in result:
            raise ValueError("Invalid or repeated original session")
        result[trial.session] = trial
    return result


def _aligned_originals(
    baseline: tuple[ActionTrial, ...], candidate: tuple[ActionTrial, ...],
    cuts_by_session: dict[str, tuple[int, ...]],
) -> Iterator[tuple[ActionTrial, ActionTrial, tuple[int, ...]]]:
    left, right = _index(baseline), _index(candidate)
    if (type(cuts_by_session) is not dict or left.keys() != right.keys()
            or left.keys() != cuts_by_session.keys()):
        raise ValueError("Require the same sessions and one explicit cut tuple per session")
    for session in sorted(left):
        a, b = left[session], right[session]
        if (a.group != b.group or a.duration_ns != b.duration_ns
                or a.reviewed != b.reviewed or a.reference != b.reference):
            raise ValueError("Paired group, duration, review or reference differs")
        yield a, b, cuts_by_session[session]


def _common_reviewed_ns(left: ActionTrial, right: ActionTrial) -> int:
    """Linear three-way intersection of ordered disjoint half-open intervals."""
    reviewed, a, b = left.reviewed, left.observed, right.observed
    i = j = k = total = 0
    while i < len(reviewed) and j < len(a) and k < len(b):
        r, x, y = reviewed[i], a[j], b[k]
        end = min(r.end_ns, x.end_ns, y.end_ns)
        total += max(0, end - max(r.start_ns, x.start_ns, y.start_ns))
        if r.end_ns == end:
            i += 1
        if x.end_ns == end:
            j += 1
        if y.end_ns == end:
            k += 1
    return total


def _pair_report(a: ActionReport, b: ActionReport, an: NegativeExposure,
                 bn: NegativeExposure, both: int) -> ActionPairReport:
    if (a.scheduled_ns != b.scheduled_ns or a.reviewed_ns != b.reviewed_ns
            or an.reviewed_negative_ns != bn.reviewed_negative_ns):
        raise ValueError("Paired exposure differs")
    a_only = a.reviewed_observed_ns - both
    b_only = b.reviewed_observed_ns - both
    neither = a.reviewed_ns - both - a_only - b_only
    if min(both, a_only, b_only, neither) < 0:
        raise ValueError("Inconsistent paired coverage")
    return ActionPairReport(a, b, an, bn, PairedReviewedCoverage(both, a_only, b_only, neither))


def _sum_negative(values: tuple[NegativeExposure, ...]) -> NegativeExposure:
    return NegativeExposure(
        sum(v.reviewed_negative_ns for v in values),
        sum(v.observed_negative_ns for v in values),
        sum(v.false_alerts for v in values),
        sum(v.unsupported_false_alerts for v in values),
    )


def _accumulate_original(
    original: ActionTrial, cuts: tuple[int, ...], total: _ReportAccumulator,
    group: _ReportAccumulator, options: dict[str, int],
) -> NegativeExposure:
    blocks = tuple(block.trial for block in partition_action_trial(original, cuts))
    for block in blocks:
        report = evaluate_action_trial(block, **options)
        total.add(report)
        group.add(report)
    return evaluate_negative_exposure(blocks)


def compare_action_trials(
    baseline: tuple[ActionTrial, ...], candidate: tuple[ActionTrial, ...], *,
    cuts_by_session: dict[str, tuple[int, ...]], iou_numerator: int,
    iou_denominator: int, max_transition_gap_ns: int,
) -> ActionComparison:
    """Compare complete originals; require one common independent cut map.

    The caller authenticates model/input/reference identities, authorization,
    provenance, exhaustive review and group independence. Equal trial metadata
    cannot prove these. An omitted original must be supplied with empty
    observed/predicted tuples, not removed. Coverage may differ by candidate;
    it is never restricted to the common intersection. No inference or fit.
    """
    _threshold(iou_numerator, iou_denominator, max_transition_gap_ns)
    left_total, right_total = _ReportAccumulator(), _ReportAccumulator()
    left_groups: defaultdict[str, _ReportAccumulator] = defaultdict(_ReportAccumulator)
    right_groups: defaultdict[str, _ReportAccumulator] = defaultdict(_ReportAccumulator)
    left_negative: defaultdict[str, NegativeExposure] = defaultdict(NegativeExposure)
    right_negative: defaultdict[str, NegativeExposure] = defaultdict(NegativeExposure)
    common: dict[str, int] = {}
    sessions = 0
    options = dict(iou_numerator=iou_numerator, iou_denominator=iou_denominator,
                   max_transition_gap_ns=max_transition_gap_ns)
    for a, b, cuts in _aligned_originals(baseline, candidate, cuts_by_session):
        sessions += 1
        # Original session IDs are unique; their partition IDs are injective.
        # Release each original's blocks before processing the next one.
        for original, total, groups, negative in (
            (a, left_total, left_groups, left_negative),
            (b, right_total, right_groups, right_negative),
        ):
            exposure = _accumulate_original(original, cuts, total, groups[original.group], options)
            negative[original.group] = _sum_negative((negative[original.group], exposure))
        common[a.group] = common.get(a.group, 0) + _common_reviewed_ns(a, b)

    pairs = {
        group: _pair_report(left_groups[group].finish(), right_groups[group].finish(),
                            left_negative[group], right_negative[group], common[group])
        for group in sorted(common)
    }
    total = _pair_report(left_total.finish(), right_total.finish(),
                         _sum_negative(tuple(p.baseline_negative for p in pairs.values())),
                         _sum_negative(tuple(p.candidate_negative for p in pairs.values())),
                         sum(common.values()))
    return ActionComparison(total, pairs, sessions, iou_numerator, iou_denominator,
                            max_transition_gap_ns)


@dataclass(frozen=True, slots=True)
class ReferenceHits:
    both: int
    baseline_only: int
    candidate_only: int
    neither: int

    @property
    def references(self) -> int:
        return self.both + self.baseline_only + self.candidate_only + self.neither


@dataclass(frozen=True, slots=True)
class PairedReferenceOutcomes:
    total: ReferenceHits
    by_group: dict[str, ReferenceHits]
    by_class: dict[int, ReferenceHits]
    session_count: int
    iou_numerator: int
    iou_denominator: int


def _matched_references(trial: ActionTrial, numerator: int, denominator: int) -> set[int]:
    reviewed = _Coverage(trial.reviewed, trial.duration_ns)
    observed = _Coverage(trial.observed, trial.duration_ns)
    eligible = [
        reviewed.contains(p.span.start_ns, p.span.end_ns, p.confirmation_ns)
        and observed.contains(p.span.start_ns, p.span.end_ns, p.confirmation_ns)
        for p in trial.predicted
    ]
    matches, _ = _match(trial.reference, trial.predicted, eligible, numerator, denominator)
    return set(matches.values())


def compare_reference_outcomes(
    baseline: tuple[ActionTrial, ...], candidate: tuple[ActionTrial, ...], *,
    cuts_by_session: dict[str, tuple[int, ...]], iou_numerator: int, iou_denominator: int,
) -> PairedReferenceOutcomes:
    """Count common and discordant reference hits on the same independent clock.

    Reuse the evaluator's eligibility, one-to-one matching and physical cuts.
    Keep all references, including those omitted by both methods. This is a
    descriptive complement, not a significance test, calibration or permission.
    """
    _threshold(iou_numerator, iou_denominator, 0)
    total = [0, 0, 0, 0]
    groups: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    classes: defaultdict[int, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    sessions = 0
    for a, b, cuts in _aligned_originals(baseline, candidate, cuts_by_session):
        sessions += 1
        group = groups[a.group]
        left = partition_action_trial(a, cuts)
        right = partition_action_trial(b, cuts)
        for aa, bb in zip(left, right):
            hits_a = _matched_references(aa.trial, iou_numerator, iou_denominator)
            hits_b = _matched_references(bb.trial, iou_numerator, iou_denominator)
            for i, reference in enumerate(aa.trial.reference):
                cell = (0 if i in hits_a else 2) + (0 if i in hits_b else 1)
                total[cell] += 1
                group[cell] += 1
                classes[reference.label][cell] += 1
    return PairedReferenceOutcomes(
        ReferenceHits(*total),
        {key: ReferenceHits(*value) for key, value in sorted(groups.items())},
        {key: ReferenceHits(*value) for key, value in sorted(classes.items())},
        sessions, iou_numerator, iou_denominator,
    )
