import pytest

from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trial, partition_action_trial,
)
from sanvic.offline_action_negative import NegativeExposure, evaluate_negative_exposure
from sanvic.temporal import Interval, MAX_NS


def make(reviewed, observed, reference=(), predicted=(), *, duration=100, session='clip'):
    return ActionTrial(session, 'group', duration, tuple(Interval(*s) for s in reviewed),
                       tuple(Interval(*s) for s in observed),
                       tuple(ReferenceAction(label, Interval(a, b)) for label, a, b in reference),
                       tuple(PredictedAction(label, Interval(a, b), a) for label, a, b in predicted))


def test_negative_exposure_distinguishes_mixed_and_unknown_alerts():
    clip = make(((0, 80),), ((0, 100),), ((0, 30, 50),),
                ((0, 0, 10), (1, 25, 35), (0, 50, 60), (1, 90, 100)))
    assert evaluate_negative_exposure((clip,)) == NegativeExposure(60, 60, 2, 0)
    counts = evaluate_action_trial(clip).counts
    assert (counts.fp, counts.fn, counts.unknown) == (3, 1, 1)


def test_missing_inference_does_not_reduce_reviewed_denominator():
    clip = make(((0, 100),), ((0, 10), (40, 60)), ((1, 40, 50),), ((0, 70, 90),))
    assert evaluate_negative_exposure((clip,)) == NegativeExposure(90, 20, 1, 1)


def test_partition_and_adjacent_coverage_conserve_counts():
    clip = make(((0, 20), (20, 80)), ((0, 10), (10, 70)), ((1, 20, 40),),
                ((0, 0, 10), (1, 20, 40), (0, 60, 70)))
    blocks = partition_action_trial(clip, (20, 40, 60, 80))
    assert evaluate_negative_exposure((b.trial for b in blocks)) == evaluate_negative_exposure((clip,))
    assert evaluate_negative_exposure((clip,)) == NegativeExposure(60, 50, 2, 0)


def test_review_hole_is_not_negative():
    clip = make(((0, 20), (40, 100)), ((0, 100),), predicted=((0, 10, 50),))
    assert evaluate_negative_exposure((clip,)) == NegativeExposure(80, 80, 0, 0)


def test_exact_high_pts_and_one_nanosecond_negative():
    start = 2**53 + 1
    clip = make(((start, start+3),), ((start, start+3),), ((0, start, start+2),),
                ((1, start+2, start+3),), duration=MAX_NS)
    assert evaluate_negative_exposure((clip,)) == NegativeExposure(1, 1, 1, 0)


@pytest.mark.parametrize('reviewed,reference', [((), ()), (((0, 100),), ((0, 0, 100),))])
def test_undefined_rate_without_negative_time(reviewed, reference):
    report = evaluate_negative_exposure((make(reviewed, ((0, 100),), reference),))
    assert report == NegativeExposure()
    assert report.false_alerts_per_reviewed_negative_hour is None


def test_pooled_exposure_rate_not_mean_of_clip_rates():
    hour = 3_600_000_000_000
    a = make(((0, hour),), (), predicted=((0, 0, 1),), duration=hour, session='a')
    b = make(((0, 3*hour),), (), duration=3*hour, session='b')
    report = evaluate_negative_exposure((a, b))
    assert report == NegativeExposure(4*hour, 0, 1, 1)
    assert report.false_alerts_per_reviewed_negative_hour == .25


def test_duplicate_session_rejected():
    clip = make((), ())
    with pytest.raises(ValueError, match='repeated session'):
        evaluate_negative_exposure((clip, clip))


def test_legacy_endpoint_not_accepted_as_r1_alert():
    clip = ActionTrial('clip', 'g', 100, (Interval(0, 100),), (), (),
                       (PredictedAction(0, Interval(10, 20), 20),))
    with pytest.raises(ValueError, match='exclusive ends'):
        evaluate_negative_exposure((clip,))


def test_empty_input_and_zero_alert_rate():
    assert evaluate_negative_exposure(()) == NegativeExposure()
    assert evaluate_negative_exposure((make(((0, 100),), ()),)).false_alerts_per_reviewed_negative_hour == 0


def test_exhaustive_small_intervals_against_integer_cell_oracle():
    # Independent finite-set oracle: no float, interval helper or matching.
    duration = 6
    for a in range(duration):
        for b in range(a+1, duration+1):
            for c in range(duration):
                for d in range(c+1, duration+1):
                    for e in range(duration):
                        for f in range(e+1, duration+1):
                            clip = make(((0, duration),), ((c, d),), ((0, a, b),),
                                        ((1, e, f),), duration=duration)
                            neg = set(range(duration)) - set(range(a, b))
                            obs, pred = set(range(c, d)), set(range(e, f))
                            alert = int(pred <= neg)
                            expected = NegativeExposure(len(neg), len(neg & obs), alert,
                                                        int(bool(alert) and not pred <= obs))
                            assert evaluate_negative_exposure((clip,)) == expected
