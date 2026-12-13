import pytest

from sanvic.offline_action_evaluation import (
    ActionTrial, Counts, PredictedAction, ReferenceAction,
    evaluate_action_trial, evaluate_action_trials, partition_action_trial,
)
from sanvic.temporal import Interval, MAX_NS


def test_cut_between_adjacent_actions_preserves_exact_reference_and_exposure():
    clip = ActionTrial('clip', 'g', 400, (Interval(0, 400),), (Interval(0, 400),),
                       (ReferenceAction(0, Interval(0, 200)), ReferenceAction(1, Interval(200, 400))),
                       (PredictedAction(0, Interval(0, 200), 100), PredictedAction(1, Interval(200, 400), 300)))
    blocks = partition_action_trial(clip, (200,))
    assert tuple(b.clip_span for b in blocks) == (Interval(0, 200), Interval(200, 400))
    assert blocks[1].trial.predicted == (PredictedAction(1, Interval(0, 200), 100),)
    total, groups = evaluate_action_trials((b.trial for b in blocks), iou_numerator=1, iou_denominator=1)
    assert total.counts == Counts(tp=2, delays_ns=(100, 100))
    assert total.transitions == Counts()
    assert total.scheduled_ns == total.reviewed_ns == total.observed_ns == total.reviewed_observed_ns == 400
    assert groups == {'g': total}
    assert evaluate_action_trial(clip).transitions == Counts(tp=1)


def test_missing_reference_unknown_and_empty_gap_remain_in_denominator():
    clip = ActionTrial('clip', 'g', 500, (Interval(0, 200),),
                       (Interval(0, 100), Interval(300, 500)), (ReferenceAction(0, Interval(0, 200)),),
                       (PredictedAction(1, Interval(300, 400), 350),))
    blocks = partition_action_trial(clip, (200, 300))
    assert blocks[1].trial.duration_ns == 100
    assert blocks[1].trial.reference == blocks[1].trial.predicted == blocks[1].trial.observed == ()
    total, _ = evaluate_action_trials(b.trial for b in blocks)
    assert total.counts == Counts(fn=1, unknown=1)
    assert (total.scheduled_ns, total.reviewed_ns, total.observed_ns, total.reviewed_observed_ns) == (500, 200, 300, 100)


def test_high_pts_mapping_and_coverage_across_several_cuts():
    b = 2**53 + 1
    clip = ActionTrial('clip', 'g', MAX_NS, (Interval(b-2, b+5),), (Interval(b-1, b+4),),
                       (ReferenceAction(0, Interval(b, b+2)),), (PredictedAction(0, Interval(b, b+2), b+1),))
    blocks = partition_action_trial(clip, (b, b+2, b+3))
    assert blocks[1].trial.predicted == (PredictedAction(0, Interval(0, 2), 1),)
    assert blocks[1].clip_span.start_ns + blocks[1].trial.predicted[0].confirmation_ns == b+1
    total, _ = evaluate_action_trials((x.trial for x in blocks), iou_numerator=1, iou_denominator=1)
    assert total.counts == Counts(tp=1, delays_ns=(1,))
    assert (total.scheduled_ns, total.reviewed_ns, total.observed_ns, total.reviewed_observed_ns) == (MAX_NS, 7, 5, 5)


@pytest.mark.parametrize('cuts', [(0,), (100,), (30, 30), (40, 30), (True,), (1.0,), [30]])
def test_invalid_cuts_are_not_silently_normalized(cuts):
    clip = ActionTrial('clip', 'g', 100, (), (), (), ())
    with pytest.raises(ValueError):
        partition_action_trial(clip, cuts)


@pytest.mark.parametrize('kind', ['Reference', 'Prediction'])
def test_crossing_action_requires_adjudication_not_silent_dropping(kind):
    span = Interval(10, 90)
    ref = (ReferenceAction(0, span),) if kind == 'Reference' else ()
    pred = (PredictedAction(0, span, 30),) if kind == 'Prediction' else ()
    clip = ActionTrial('clip', 'g', 100, (Interval(0, 100),), (Interval(0, 100),), ref, pred)
    with pytest.raises(ValueError, match=f'{kind} index 0 crosses cut'):
        partition_action_trial(clip, (50,))
    assert clip.reference == ref and clip.predicted == pred


def test_r1_strict_endpoint_does_not_change_legacy_evaluator():
    clip = ActionTrial('clip', 'g', 100, (Interval(0, 100),), (Interval(0, 100),), (),
                       (PredictedAction(0, Interval(10, 20), 20),))
    assert evaluate_action_trial(clip).counts == Counts(fp=1)
    with pytest.raises(ValueError, match='strict exclusive end'):
        partition_action_trial(clip, ())


def test_no_cut_preserves_metrics_and_original_mapping():
    clip = ActionTrial('clip', 'g', 100, (Interval(0, 100),), (Interval(0, 100),),
                       (ReferenceAction(0, Interval(0, 20)),), (PredictedAction(0, Interval(0, 20), 10),))
    block, = partition_action_trial(clip, ())
    assert block.clip_span == Interval(0, 100)
    assert evaluate_action_trial(block.trial) == evaluate_action_trial(clip)
