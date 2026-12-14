from dataclasses import replace
from itertools import product

import pytest

from sanvic.offline_action_comparison import (
    PairedReviewedCoverage, _common_reviewed_ns, compare_action_trials,
)
from sanvic.offline_action_evaluation import ActionTrial, PredictedAction, ReferenceAction
from sanvic.temporal import Interval


def trial(session="a", group="g", duration=100, reviewed=(Interval(0, 100),),
          observed=(), reference=(), predicted=()):
    return ActionTrial(session, group, duration, reviewed, observed, reference, predicted)


def compare(a, b, cuts=None):
    return compare_action_trials(a, b, cuts_by_session={t.session: () for t in a} if cuts is None else cuts,
                                 iou_numerator=1, iou_denominator=2, max_transition_gap_ns=0)


def test_paired_metrics_keep_omissions_unknowns_and_full_exposure():
    refs = (ReferenceAction(0, Interval(10, 20)), ReferenceAction(1, Interval(60, 70)))
    reviewed = (Interval(0, 80), Interval(90, 100))
    a = trial(reviewed=reviewed, reference=refs, observed=(Interval(0, 50), Interval(70, 95)),
              predicted=(PredictedAction(0, Interval(10, 20), 15), PredictedAction(0, Interval(76, 79), 77)))
    b = trial(reviewed=reviewed, reference=refs, observed=(Interval(20, 75), Interval(90, 100)),
              predicted=(PredictedAction(1, Interval(60, 70), 65), PredictedAction(0, Interval(82, 85), 83)))
    result = compare((a,), (b,)).total
    assert result.reviewed_coverage == PairedReviewedCoverage(40, 25, 25, 0)
    assert (result.baseline.counts.tp, result.baseline.counts.fn, result.baseline.counts.fp) == (1, 1, 1)
    assert (result.candidate.counts.tp, result.candidate.counts.fn, result.candidate.counts.unknown) == (1, 1, 1)
    assert result.candidate.counts.unsupported == 1
    assert result.baseline_negative.reviewed_negative_ns == result.candidate_negative.reviewed_negative_ns == 70
    assert (result.baseline_negative.false_alerts, result.candidate_negative.false_alerts) == (1, 0)
    assert (result.baseline_negative.observed_negative_ns, result.candidate_negative.observed_negative_ns) == (55, 55)


def test_omitted_original_remains_in_denominators_and_groups():
    refs = (ReferenceAction(0, Interval(10, 20)),)
    a = trial(reference=refs, observed=(Interval(0, 100),), predicted=(PredictedAction(0, refs[0].span, 15),))
    b = replace(a, observed=(), predicted=())
    other = trial(session="b", group="h", observed=(Interval(0, 30),))
    result = compare((other, a), (b, other))
    assert result.session_count == 2
    assert tuple(result.by_group) == ("g", "h")
    assert result.total.baseline.counts.tp == result.total.candidate.counts.fn == 1
    assert result.by_group["g"].reviewed_coverage == PairedReviewedCoverage(0, 100, 0, 0)
    assert result.total.reviewed_coverage == PairedReviewedCoverage(30, 100, 0, 70)
    assert result.total.baseline_negative.reviewed_negative_ns == result.total.candidate_negative.reviewed_negative_ns == 190
    assert result.total.candidate.counts.recall == 0
    assert result.total.candidate.counts.precision is None


@pytest.mark.parametrize("change", [
    {"group": "other"}, {"duration_ns": 101}, {"reviewed": (Interval(0, 99),)},
    {"reference": (ReferenceAction(1, Interval(10, 20)),)},
])
def test_reject_incompatible_metadata(change):
    a = trial(reference=(ReferenceAction(0, Interval(10, 20)),))
    with pytest.raises(ValueError, match="Paired group"):
        compare((a,), (replace(a, **change),))


@pytest.mark.parametrize("left,right,cuts", [
    ((), (), {}), ((trial(), trial()), (trial(),), {"a": ()}),
    ((trial(),), (trial(), trial()), {"a": ()}),
    ((trial(),), (trial(session="b"),), {"a": ()}),
    ((trial(),), (trial(),), {}), ((trial(),), (trial(),), {"a": (), "extra": ()}),
    ((trial(),), (trial(),), {"a": [10]}), ((trial(),), (trial(),), {"a": (0,)}),
    ((trial(),), (trial(),), {"a": (50, 50)}),
])
def test_reject_incompatible_sessions_and_cut_maps(left, right, cuts):
    with pytest.raises(ValueError):
        compare(left, right, cuts)


def test_common_cut_prevents_cross_cut_transition():
    refs = (ReferenceAction(0, Interval(10, 20)), ReferenceAction(1, Interval(20, 30)))
    a = trial(reference=refs, observed=(Interval(0, 100),),
              predicted=(PredictedAction(0, refs[0].span, 15), PredictedAction(1, refs[1].span, 25)))
    b = replace(a, predicted=())
    whole = compare((a,), (b,)).total
    cut = compare((a,), (b,), {"a": (20,)}).total
    assert whole.baseline.transitions.tp == whole.candidate.transitions.fn == 1
    assert cut.baseline.transitions.tp == cut.candidate.transitions.fn == 0
    assert cut.baseline.counts.tp == cut.candidate.counts.fn == 2
    assert cut.reviewed_coverage == whole.reviewed_coverage
    assert cut.baseline_negative == whole.baseline_negative


def test_incompatible_cut_or_nonexclusive_confirmation_rejected():
    r = trial(reference=(ReferenceAction(0, Interval(10, 30)),))
    with pytest.raises(ValueError, match="Reference index"):
        compare((r,), (r,), {"a": (20,)})
    p = trial(predicted=(PredictedAction(0, Interval(10, 30), 15),))
    with pytest.raises(ValueError, match="Prediction index"):
        compare((trial(),), (p,), {"a": (20,)})
    p = trial(predicted=(PredictedAction(0, Interval(10, 30), 30),))
    with pytest.raises(ValueError, match="strict exclusive end"):
        compare((p,), (trial(),))


def test_uint63_exact_coverage_and_no_reviewed_negative_denominator():
    t = 2**53 + 17
    a = trial(duration=t + 10, reviewed=(Interval(t, t + 5),), observed=(Interval(t, t + 3),),
              reference=(ReferenceAction(0, Interval(t, t + 5)),))
    b = replace(a, observed=(Interval(t + 2, t + 5),))
    result = compare((a,), (b,)).total
    assert result.reviewed_coverage == PairedReviewedCoverage(1, 2, 2, 0)
    assert result.baseline_negative.false_alerts_per_reviewed_negative_hour is None
    assert result.candidate_negative.false_alerts_per_reviewed_negative_hour is None


def _spans(mask):
    return tuple(Interval(i, i + 1) for i in range(4) if mask & (1 << i))


def test_three_way_intersection_against_discrete_oracle():
    for r, a, b in product(range(16), repeat=3):
        left = trial(duration=4, reviewed=_spans(r), observed=_spans(a))
        right = replace(left, observed=_spans(b))
        assert _common_reviewed_ns(left, right) == (r & a & b).bit_count()


@pytest.mark.parametrize("n,d,gap", [(0, 2, 0), (3, 2, 0), (1, 2, -1), (True, 2, 0)])
def test_invalid_shared_threshold(n, d, gap):
    with pytest.raises(ValueError):
        compare_action_trials((trial(),), (trial(),), cuts_by_session={"a": ()},
                              iou_numerator=n, iou_denominator=d, max_transition_gap_ns=gap)
