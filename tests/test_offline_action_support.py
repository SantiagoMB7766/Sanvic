from dataclasses import replace
from itertools import product

import pytest

from sanvic.offline_action_evaluation import ActionTrial, PredictedAction, ReferenceAction
from sanvic.offline_action_support import ReferenceSupport, SupportCounts, summarize_reference_support
from sanvic.temporal import Interval


def report(*trials, cuts=None):
    return summarize_reference_support(trials, cuts_by_session=({t.session: () for t in trials}
                                       if cuts is None else cuts), iou_numerator=1, iou_denominator=2)


def trial(session='a', group='g', *, duration=20, observed=(), reference=(), predicted=()):
    return ActionTrial(session, group, duration, (Interval(0, duration),), observed, reference, predicted)


def test_coverage_buckets_keep_partial_hits_and_complete_misses():
    refs = (ReferenceAction(0, Interval(0, 4)), ReferenceAction(1, Interval(4, 8)),
            ReferenceAction(0, Interval(8, 12)), ReferenceAction(1, Interval(12, 16)))
    a = trial(reference=refs, observed=(Interval(4, 6), Interval(8, 16)),
              predicted=(PredictedAction(1, Interval(4, 6), 5), PredictedAction(1, Interval(12, 16), 13)))
    b = trial('b', 'empty')
    result = report(a, b, cuts={'a': (8,), 'b': ()})
    assert result.total == ReferenceSupport(SupportCounts(0, 1, 4, 0), SupportCounts(1, 0, 4, 2),
                                            SupportCounts(1, 1, 8, 8))
    zero = SupportCounts(0, 0, 0, 0)
    assert result.by_group == {'empty': ReferenceSupport(zero, zero, zero), 'g': result.total}
    assert result.by_class == {0: ReferenceSupport(SupportCounts(0, 1, 4, 0), zero, SupportCounts(0, 1, 4, 4)),
                               1: ReferenceSupport(zero, SupportCounts(1, 0, 4, 2), SupportCounts(1, 0, 4, 4))}
    assert result.session_count == 2


def test_exhaustive_reference_support_against_discrete_oracle():
    refs = tuple(ReferenceAction(i % 2, Interval(i*2, i*2+2)) for i in range(4))
    preds = tuple(PredictedAction(r.label, r.span, r.span.start_ns) for r in refs)
    for coverage, emitted in product(range(256), range(16)):
        spans = tuple(Interval(i, i+1) for i in range(8) if coverage & (1 << i))
        result = report(trial(duration=8, observed=spans, reference=refs,
                              predicted=tuple(p for i, p in enumerate(preds) if emitted & (1 << i)))).total
        expected = [[0, 0, 0, 0] for _ in range(3)]
        for i in range(4):
            count = ((coverage >> (2*i)) & 3).bit_count()
            row = expected[count]
            row[0 if count == 2 and emitted & (1 << i) else 1] += 1
            row[2] += 2
            row[3] += count
        assert result == ReferenceSupport(*(SupportCounts(*row) for row in expected))


def test_exact_nanoseconds_and_disjoint_coverage():
    t = 2**53 + 17
    a = trial(duration=t+5, reference=(ReferenceAction(0, Interval(t, t+4)),),
              observed=(Interval(t, t+1), Interval(t+2, t+4)),
              predicted=(PredictedAction(0, Interval(t+2, t+4), t+3),))
    assert report(a).total.partial == SupportCounts(1, 0, 4, 3)


@pytest.mark.parametrize('kind', ['empty', 'duplicate', 'missing_cut', 'extra_cut', 'cross_cut', 'exclusive', 'threshold'])
def test_reject_incompatible_inputs(kind):
    a = trial(reference=(ReferenceAction(0, Interval(0, 4)),))
    trials, cuts, numerator = (a,), {'a': ()}, 1
    if kind == 'empty':
        trials = ()
    elif kind == 'duplicate':
        trials = (a, a)
    elif kind == 'missing_cut':
        cuts = {}
    elif kind == 'extra_cut':
        cuts = {'a': (), 'b': ()}
    elif kind == 'cross_cut':
        cuts = {'a': (2,)}
    elif kind == 'exclusive':
        trials = (replace(a, predicted=(PredictedAction(0, Interval(0, 4), 4),)),)
    else:
        numerator = 0
    with pytest.raises(ValueError):
        summarize_reference_support(trials, cuts_by_session=cuts, iou_numerator=numerator, iou_denominator=2)
