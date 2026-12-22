from itertools import product
import random

import pytest

from sanvic.temporal import Interval, MAX_NS
from sanvic.offline_action_evaluation import (
    ActionTrial, Counts, ReferenceAction, PredictedAction,
    evaluate_action_trial, evaluate_action_trials, partition_action_trial,
)


def r(label, a, b):
    return ReferenceAction(label, Interval(a, b))


def p(label, a, b, t=None):
    return PredictedAction(label, Interval(a, b), a if t is None else t)


def trial(ref=(), pred=(), *, duration=100, reviewed=None, observed=None, session='s', group='g'):
    full = (Interval(0, duration),)
    return ActionTrial(session, group, duration, full if reviewed is None else reviewed,
                       full if observed is None else observed, tuple(ref), tuple(pred))


def test_counts_omissions_duplicates_unknown_and_latency():
    t = trial([r(0, 0, 20), r(1, 25, 45), r(2, 50, 60)],
              [p(0, 0, 10, 5), p(0, 10, 20, 15), p(1, 25, 45, 30),
               p(3, 70, 80), p(2, 90, 99)],
              reviewed=(Interval(0, 85),), observed=(Interval(0, 21), Interval(24, 35), Interval(70, 100)))
    out = evaluate_action_trial(t)
    assert out.counts == Counts(tp=1, fp=3, fn=2, unknown=1, duplicates=1,
                                unsupported=1, delays_ns=(5,))
    assert out.counts.precision == .25
    assert out.counts.precision_lower == .2
    assert out.counts.recall == 1/3
    assert out.counts.f1 == 2/7
    assert out.counts.late_quantile_ns(95, include_missed=False) == 5
    assert out.counts.late_quantile_ns(95, include_missed=True) is None
    assert out.by_class[2].fn == out.by_class[2].unknown == 1
    assert out.reviewed_observed_ns == 47
    assert out.reviewed_coverage == 47/85
    assert out.observed_coverage == .62


def test_adjacent_coverage_and_transition_success():
    t = trial([r(0, 0, 10), r(1, 10, 20)], [p(0, 0, 10, 10), p(1, 10, 20, 15)],
              observed=(Interval(0, 10), Interval(10, 100)))
    out = evaluate_action_trial(t)
    assert out.counts.tp == 2
    assert out.transitions.tp == 1 and out.transitions.f1 == 1
    assert out.counts.delays_ns == (10, 5)


def test_gap_does_not_create_transition():
    t = trial([r(0, 0, 10), r(1, 20, 30)], [p(0, 0, 10), p(1, 20, 30)],
              observed=(Interval(0, 10), Interval(20, 100)))
    out = evaluate_action_trial(t, max_transition_gap_ns=10)
    assert out.counts.tp == 2
    assert out.transitions == Counts(fn=1)


def test_unreviewed_bridge_is_unknown_not_false():
    t = trial([r(0, 0, 10), r(1, 20, 30)], [p(0, 0, 10), p(1, 20, 30)],
              reviewed=(Interval(0, 10), Interval(20, 100)))
    out = evaluate_action_trial(t, max_transition_gap_ns=10)
    assert out.counts.tp == 2 and out.transitions == Counts(unknown=1)


def test_wrong_sequence_and_missed_intermediate():
    t = trial([r(0, 0, 10), r(1, 10, 20), r(2, 20, 30)], [p(0, 0, 10), p(2, 20, 30)])
    out = evaluate_action_trial(t, max_transition_gap_ns=10)
    assert out.transitions == Counts(fp=1, fn=2)


def test_confirmation_at_unobserved_boundary():
    t = trial([r(0, 0, 10)], [p(0, 0, 10, 10)], observed=(Interval(0, 10),))
    assert evaluate_action_trial(t).counts == Counts(fp=1, fn=1, unsupported=1)


def test_exact_high_timestamp_iou_and_touching():
    a = MAX_NS-100
    t = trial([r(0, a, a+10), r(1, a+20, a+30)],
              [p(0, a+5, a+10), p(1, a+30, a+40)], duration=MAX_NS)
    assert evaluate_action_trial(t).counts == Counts(tp=1, fp=1, fn=1, delays_ns=(5,))
    assert evaluate_action_trial(t, iou_numerator=500000001, iou_denominator=1000000000).counts.tp == 0


def test_early_confirmation_preserved_and_quantile_clamped():
    out = evaluate_action_trial(trial([r(0, 10, 20)], [p(0, 5, 20)]))
    assert out.counts.delays_ns == (-5,)
    assert out.counts.late_quantile_ns(100, include_missed=True) == 0


def test_aggregate_group_counts_and_duplicate_session_rejected():
    a = trial([r(0, 0, 10)], [p(0, 0, 10)], session='a', group='one')
    b = trial([r(0, 0, 10)], [], session='b', group='two')
    c = trial([], [p(1, 0, 10)], session='c', group='one')
    total, groups = evaluate_action_trials([a, b, c])
    assert total.counts == Counts(tp=1, fp=1, fn=1, delays_ns=(0,))
    assert groups['one'].counts.fp == 1 and groups['two'].counts.fn == 1
    assert total.scheduled_ns == 300 and total.by_class[0].recall == .5
    with pytest.raises(ValueError):
        evaluate_action_trials([a, a])


def test_empty_and_unreviewed_not_perfect():
    out = evaluate_action_trial(trial(pred=[p(0, 0, 10)], reviewed=(), observed=()))
    assert out.counts == Counts(unknown=1, unsupported=1)
    assert out.counts.precision is out.counts.recall is out.counts.f1 is None
    assert out.counts.precision_lower == 0
    assert out.reviewed_coverage is None
    empty, groups = evaluate_action_trials([])
    assert empty.counts == Counts() and groups == {}


@pytest.mark.parametrize('bad', [(0, 1, 0), (2, 1, 0), (True, 1, 0), (1, 2, -1), (1, 0, 0)])
def test_threshold_validation(bad):
    with pytest.raises(ValueError):
        evaluate_action_trials([], iou_numerator=bad[0], iou_denominator=bad[1], max_transition_gap_ns=bad[2])


@pytest.mark.parametrize('kind', ['overlap', 'outside', 'unknown_ref', 'coverage_overlap', 'bad_label', 'bad_confirm'])
def test_input_validation(kind):
    with pytest.raises(ValueError):
        if kind == 'overlap':
            trial(pred=[p(0, 0, 10), p(1, 5, 20)])
        elif kind == 'outside':
            trial(ref=[r(0, 90, 101)])
        elif kind == 'unknown_ref':
            trial(ref=[r(0, 0, 10)], reviewed=())
        elif kind == 'coverage_overlap':
            trial(observed=(Interval(0, 10), Interval(5, 20)))
        elif kind == 'bad_label':
            r(True, 0, 10)
        else:
            p(0, 0, 10, 11)


def oracle(reference, predicted, num, den):
    # Exhaustive assignment, independent of sweep/order or greedy assumptions.
    options = []
    for x in predicted:
        row = [-1]
        for i, y in enumerate(reference):
            a, b = x.span, y.span
            inter = max(0, min(a.end_ns,b.end_ns)-max(a.start_ns,b.start_ns))
            union = a.duration_ns+b.duration_ns-inter
            if x.label == y.label and inter and inter*den >= union*num:
                row.append(i)
        options.append(row)
    return max((len(used) for assignment in product(*options)
                if len(used := {i for i in assignment if i >= 0}) == sum(i >= 0 for i in assignment)), default=0)


def test_random_exact_cardinality_against_independent_oracle():
    rng = random.Random(276)
    for _ in range(2500):
        a, b = [], []
        for target, make in ((a, r), (b, p)):
            pos = rng.randrange(4)
            for _ in range(rng.randrange(6)):
                end = pos+rng.randrange(1, 11)
                target.append(make(rng.randrange(3), pos, end))
                pos = end+rng.randrange(4)
        num, den = rng.choice([(1, 10), (1, 4), (1, 2), (1, 1)])
        out = evaluate_action_trial(trial(a, b), iou_numerator=num, iou_denominator=den)
        assert out.counts.tp == oracle(a, b, num, den)
        assert out.counts.tp+out.counts.fn == len(a)
        assert out.counts.tp+out.counts.fp == len(b)


def test_action_delivery_r1_cut_at_adjacent_pts_preserves_counts_without_transition():
    ms = 1_000_000
    width = 200 * ms
    # The reader marks an explicit cut at width, not an observation-time gap.
    # A single trial would merge adjacent coverage and invent a transition.
    joined = trial([r(0, 0, width), r(1, width, 2 * width)],
                   [p(0, 0, width, 100 * ms), p(1, width, 2 * width, 300 * ms)],
                   duration=2 * width, observed=(Interval(0, width), Interval(width, 2 * width)))
    assert evaluate_action_trial(joined).transitions == Counts(tp=1)
    # Evaluation-local offsets only: the source PTS mapping remains external.
    a = trial([r(0, 0, width)], [p(0, 0, width, 100 * ms)], duration=width, session='clip-a')
    b = trial([r(1, 0, width)], [p(1, 0, width, 100 * ms)], duration=width, session='clip-b')
    total, groups = evaluate_action_trials([a, b], iou_numerator=1, iou_denominator=1)
    assert total.counts == Counts(tp=2, delays_ns=(100 * ms, 100 * ms))
    assert total.transitions == Counts()
    assert total.scheduled_ns == total.reviewed_ns == total.observed_ns == 2 * width
    assert total.reviewed_observed_ns == 2 * width
    assert groups == {'g': total}


def test_action_delivery_r1_partition_keeps_omission_unknown_and_exposure():
    ms = 1_000_000
    width = 200 * ms
    # An adjudicated action lost before valid closure stays in the denominator.
    a = trial([r(0, 0, width)], duration=width, observed=(Interval(0, 100 * ms),), session='clip-a')
    # An emitted candidate in an unreviewed block is unknown, not a known FP.
    b = trial(pred=[p(1, 0, 100 * ms, 50 * ms)], duration=width, reviewed=(), session='clip-b')
    total, groups = evaluate_action_trials([a, b])
    assert total.counts == Counts(fn=1, unknown=1)
    assert total.by_class[0] == Counts(fn=1)
    assert total.by_class[1] == Counts(unknown=1)
    assert total.scheduled_ns == 400 * ms
    assert total.reviewed_ns == 200 * ms
    assert total.observed_ns == 300 * ms
    assert total.reviewed_observed_ns == 100 * ms
    assert total.transitions == Counts()
    assert groups == {'g': total}


def test_action_delivery_r1_exclusive_endpoint_exact_above_js_safe_integer():
    start = 2**53 + 1
    confirmation = start + 100_000_000
    end = start + 200_000_000
    # The last admitted PTS may equal confirmation, but cannot be the exclusive end.
    ref = [r(0, start, end)]
    exact = trial(ref, [p(0, start, end, confirmation)], duration=end)
    truncated = trial(ref, [p(0, start, end - 1, confirmation)], duration=end)
    assert evaluate_action_trial(exact, iou_numerator=1, iou_denominator=1).counts == Counts(
        tp=1, delays_ns=(100_000_000,))
    assert evaluate_action_trial(truncated, iou_numerator=1, iou_denominator=1).counts == Counts(fp=1, fn=1)


def test_per_class_accumulation_preserves_order_and_all_outcomes():
    t = trial([r(2, 0, 10), r(0, 15, 25), r(2, 30, 40),
               r(1, 45, 55), r(0, 60, 70)],
              [p(2, 0, 10, 3), p(0, 13, 25, 13), p(2, 30, 35, 32),
               p(2, 35, 40, 36), p(1, 45, 55, 48), p(3, 80, 90)],
              reviewed=(Interval(0, 75),),
              observed=(Interval(0, 45), Interval(55, 100)))
    out = evaluate_action_trial(t)
    assert list(out.by_class) == [0, 1, 2, 3]
    assert out.by_class == {
        0: Counts(tp=1, fn=1, delays_ns=(-2,)),
        1: Counts(fp=1, fn=1, unsupported=1),
        2: Counts(tp=2, fp=1, duplicates=1, delays_ns=(3, 2)),
        3: Counts(unknown=1),
    }
    assert out.counts == Counts(tp=3, fp=2, fn=2, unknown=1, duplicates=1,
                                unsupported=1, delays_ns=(-2, 3, 2))



def test_streamed_aggregate_preserves_session_and_class_delay_order():
    def sessions():
        for i, group in enumerate(('z', 'a', 'z')):
            yield trial([r(2, 0, 10), r(0, 10, 20)],
                        [p(2, 0, 10, i + 1), p(0, 10, 20, 15 + i)],
                        session=str(i), group=group)

    total, groups = evaluate_action_trials(sessions())
    assert list(groups) == ['a', 'z']
    assert list(total.by_class) == [0, 2]
    assert total.counts.delays_ns == (5, 1, 6, 2, 7, 3)
    assert total.by_class[0].delays_ns == (5, 6, 7)
    assert total.by_class[2].delays_ns == (1, 2, 3)
    assert groups['z'].counts.delays_ns == (5, 1, 7, 3)
    assert total.transitions == Counts(tp=3)
    assert total.scheduled_ns == total.reviewed_observed_ns == 300


@pytest.mark.parametrize('origin', [0, 2**53 + 17])
def test_partition_without_cuts_reuses_values_and_preserves_exact_report(origin):
    reviewed = (Interval(origin, origin + 10), Interval(origin + 10, origin + 20))
    observed = (Interval(origin, origin + 8), Interval(origin + 12, origin + 30))
    t = trial([r(2, origin, origin + 10), r(0, origin + 10, origin + 20)],
              [p(2, origin, origin + 8, origin + 7),
               p(0, origin + 12, origin + 20, origin + 19),
               p(1, origin + 25, origin + 30)],
              duration=origin + 30, reviewed=reviewed, observed=observed,
              session='original:block:0', group='group')
    (block,) = partition_action_trial(t, ())
    assert block.clip_span == Interval(0, t.duration_ns)
    local = block.trial
    assert local.session == 'original:block:0:block:0' and local.group == t.group
    assert local.duration_ns == t.duration_ns
    assert local.reviewed == t.reviewed and local.observed == t.observed
    assert local.reference == t.reference and local.predicted == t.predicted
    assert evaluate_action_trial(local) == evaluate_action_trial(t)
    # Adjacent review intervals are retained rather than canonicalized away.
    assert len(local.reviewed) == 2


def test_partition_without_cuts_keeps_empty_original_and_strict_end_guard():
    t = trial(reviewed=(), observed=())
    (block,) = partition_action_trial(t, ())
    assert block.trial.session == 's:block:0'
    assert block.trial.reviewed == block.trial.observed == ()
    assert evaluate_action_trial(block.trial) == evaluate_action_trial(t)
    invalid = trial(pred=[p(0, 0, 10, 5), p(1, 10, 20, 20)])
    with pytest.raises(ValueError, match='Prediction index 1 lacks a strict exclusive end'):
        partition_action_trial(invalid, ())
