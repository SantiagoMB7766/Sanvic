"""Paired offline action evaluation on the same independent reference clock."""

from dataclasses import dataclass

from .offline_action_evaluation import (
    ActionReport, ActionTrial, evaluate_action_trials, partition_action_trial,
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
    left, right = _index(baseline), _index(candidate)
    if (type(cuts_by_session) is not dict or left.keys() != right.keys()
            or left.keys() != cuts_by_session.keys()):
        raise ValueError("Require the same sessions and one explicit cut tuple per session")
    left_blocks: list[ActionTrial] = []
    right_blocks: list[ActionTrial] = []
    left_groups: dict[str, list[ActionTrial]] = {}
    right_groups: dict[str, list[ActionTrial]] = {}
    common: dict[str, int] = {}
    for session in sorted(left):
        a, b = left[session], right[session]
        if (a.group != b.group or a.duration_ns != b.duration_ns
                or a.reviewed != b.reviewed or a.reference != b.reference):
            raise ValueError("Paired group, duration, review or reference differs")
        cuts = cuts_by_session[session]
        # Partition even when cuts is empty: r1 requires strict exclusive ends.
        aa = [block.trial for block in partition_action_trial(a, cuts)]
        bb = [block.trial for block in partition_action_trial(b, cuts)]
        left_blocks.extend(aa)
        right_blocks.extend(bb)
        left_groups.setdefault(a.group, []).extend(aa)
        right_groups.setdefault(a.group, []).extend(bb)
        common[a.group] = common.get(a.group, 0) + _common_reviewed_ns(a, b)

    options = dict(iou_numerator=iou_numerator, iou_denominator=iou_denominator,
                   max_transition_gap_ns=max_transition_gap_ns)
    at, ag = evaluate_action_trials(left_blocks, **options)
    bt, bg = evaluate_action_trials(right_blocks, **options)
    pairs = {
        group: _pair_report(ag[group], bg[group],
                            evaluate_negative_exposure(left_groups[group]),
                            evaluate_negative_exposure(right_groups[group]), common[group])
        for group in sorted(common)
    }
    total = _pair_report(at, bt, _sum_negative(tuple(p.baseline_negative for p in pairs.values())),
                         _sum_negative(tuple(p.candidate_negative for p in pairs.values())),
                         sum(common.values()))
    return ActionComparison(total, pairs, len(left), iou_numerator, iou_denominator,
                            max_transition_gap_ns)
