"""Generated independent plans, never fed into physical prediction."""

from dataclasses import replace

import pytest

from sanvic.offline_crossing_evaluation import Reference, Span, Trial
from sanvic.offline_crossing_uncertainty import group_sensitivity
from sanvic.offline_physical_decision import (
    FootprintEnvelope, PhysicalObservation, evaluate_physical_evidence,
)
from sanvic.offline_physical_trial import PhysicalRun, assess_physical
from sanvic.temporal import Interval, ObservationRef, SessionClock

TIMES = (0, 40, 80)


def plan(name='a', label='positive', group='g1'):
    reference = Reference(Span(79, 81), 1) if label == 'positive' else None
    return Trial(name, group, Span(0, 100), label, (), (), reference)


def run(name='a', xs=(-20, 0, 20), close='source_closed'):
    rows = (PhysicalObservation(
        ObservationRef(name, TIMES[i], i),
        FootprintEnvelope(x-5, x-4, x+4, x+5) if x is not None else None,
        True, True, True) for i, x in enumerate(xs))
    decision = evaluate_physical_evidence(
        SessionClock('lab', name, 'video_position', 'reported', 40), rows,
        expected_ns=TIMES, scale_mm=100, calibration_id='generated', margin=.08,
        max_gap_ns=80, max_crossing_ns=200, close_reason=close)
    return PhysicalRun(name, TIMES, decision)


def score(plans, runs):
    return assess_physical(iter(plans), iter(runs), tolerance_ns=0)


def test_one_pass_join_retains_missing_positive_and_false_alerts():
    a = score([plan(), plan('b'), plan('c', 'negative', 'g2'),
               plan('d', 'ambiguous', 'g2'), plan('e', 'negative')],
              [run(), run('c'), run('d')])
    m = a.total
    assert (a.missing_sessions, a.incomplete_sessions, a.abstaining_sessions) == (2, 0, 0)
    assert (m.tp, m.fn, m.fp_known, m.negative_fp) == (1, 1, 1, 1)
    assert m.mandatory_violations == m.ambiguous_emissions == 1
    assert m.recall == m.precision_known == .5
    assert m.scheduled_ns == 500 and m.evaluable_ns == 162
    assert m.negative_evaluable_ns == 81 and m.delay_upper_ns == (1,)
    assert m.delay_quantile_ns(95, include_missed=True) is None
    assert a.by_group['g1'].positive_windows == 2
    assert a.by_group['g2'].negative_fp == 1
    assert group_sensitivity(a.by_group, replicates=100, seed=52).group_count == 2


def test_abstention_cancelled_short_and_missing_are_distinct():
    a = score([plan(x) for x in 'abcd'],
              [run('b', (-20, None, 20)), run('c', (-20, 0)), run('d', close='cancelled')])
    assert (a.missing_sessions, a.incomplete_sessions, a.abstaining_sessions) == (1, 2, 1)
    assert a.abstaining_observations > 0
    assert a.total.fn == 4 and a.total.recall == 0
    assert a.total.precision_known is None and a.total.negative_fp_per_hour is None
    assert a.total.evaluable_ns == 41+81


def test_wrong_direction_and_uncovered_reported_candidate_are_not_hidden():
    assert score([plan()], [run(xs=(20, 0, -20))]).total.fp_known == 1
    r = run()
    r = replace(r, decision=replace(r.decision, verified_coverage=(Interval(0, 40),)))
    total = score([plan()], [r]).total
    assert total.mandatory_violations == total.fp_known == total.fn == 1
    assert total.tp == 0


@pytest.mark.parametrize('bad', [
    dict(complete=False), dict(observations=2), dict(abstentions=1),
    dict(abstentions=-1), dict(observations=True), dict(candidate=None),
    dict(verified_coverage=(Interval(0, 45),)), dict(verified_coverage=(Interval(0, 100),)),
    dict(verified_coverage=(Interval(0, 40), Interval(40, 80))),
    dict(reason='no_candidate'),
])
def test_bad_decision(bad):
    r = run()
    with pytest.raises(ValueError):
        score([plan()], [replace(r, decision=replace(r.decision, **bad))])


@pytest.mark.parametrize('indexes', [(0, 0, 2), (0, 1, 3), (False, 1, 2), (0, 2)])
def test_bad_evidence_indexes(indexes):
    r = run()
    event = replace(r.decision.candidate, evidence_frame_indexes=indexes)
    with pytest.raises(ValueError):
        score([plan()], [replace(r, decision=replace(r.decision, candidate=event))])


@pytest.mark.parametrize('times', [(), (0, 80, 40), (1, 40, 80), (0, 40, 100), (0, True, 80)])
def test_schedule(times):
    with pytest.raises(ValueError):
        score([plan()], [replace(run(), expected_ns=times)])


@pytest.mark.parametrize('plans,runs', [
    ([], []), ([plan(), plan()], []), ([plan('b'), plan()], []),
    ([plan()], [run(), run()]), ([plan('b')], [run()]), ([plan()], [None]),
    ([plan(), plan('b')], [run('b'), run()]),
    ([replace(plan(), coverage=(Span(0, 40),))], [run()]),
])
def test_frozen_plan_rejects_bad_join(plans, runs):
    with pytest.raises(ValueError):
        score(plans, runs)
