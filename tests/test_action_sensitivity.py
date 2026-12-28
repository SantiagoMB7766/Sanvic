from dataclasses import replace
from fractions import Fraction
from itertools import product

import pytest

from sanvic.offline_action_comparison import compare_action_trials
from sanvic.offline_action_evaluation import ActionTrial, PredictedAction, ReferenceAction
from sanvic.offline_action_sensitivity import action_group_sensitivity
from sanvic.temporal import Interval


def trial(name, group, hit, alarm):
    spans = (Interval(0, 10), Interval(20, 30))
    predictions = tuple(PredictedAction(0, span, span.start_ns)
                        for span, enabled in zip(spans, (hit, alarm)) if enabled)
    return ActionTrial(name, group, 40, (Interval(0, 40),), (Interval(0, 20),),
                       (ReferenceAction(0, spans[0]),), predictions)


def compare(a, b):
    return compare_action_trials(a, b, cuts_by_session={t.session: (20,) for t in a},
                                 iou_numerator=1, iou_denominator=2, max_transition_gap_ns=0)


def test_group_can_reverse_both_differences():
    a = tuple(trial(str(i), g, i == 2, i != 2) for i, g in enumerate("xxy"))
    b = tuple(trial(str(i), g, i != 2, i == 2) for i, g in enumerate("xxy"))
    result = action_group_sensitivity(compare(a, b))
    assert result.overall.recall_delta == Fraction(1, 3)
    assert result.overall.alerts_per_negative_hour_delta == -40_000_000_000
    row = result.without_group["x"]
    assert row.references == 1 and row.recall_delta == -1
    assert row.alerts_per_negative_hour_delta == 120_000_000_000
    assert result.without_group["y"].recall_delta == 1


def test_separate_denominators_and_single_group():
    t = trial("a", "x", False, False)
    n = replace(t, session="b", group="y", reference=())
    p = replace(t, reviewed=(Interval(0, 10),))
    rows = action_group_sensitivity(compare((p, n), (n, p))).without_group
    assert rows["x"].recall_delta is None
    assert rows["x"].alerts_per_negative_hour_delta == 0
    assert rows["y"].recall_delta == 0
    assert rows["y"].alerts_per_negative_hour_delta is None
    empty = action_group_sensitivity(compare((t,), (t,))).without_group["x"]
    assert empty.recall_delta is None and empty.alerts_per_negative_hour_delta is None


def test_against_fresh_comparisons():
    for flags in product((False, True), repeat=6):
        a = tuple(trial(str(i), g, flags[i], flags[i+3]) for i, g in enumerate("xyz"))
        b = tuple(trial(str(i), g, flags[i+3], flags[i]) for i, g in enumerate("xyz"))
        for g, row in action_group_sensitivity(compare(a, b)).without_group.items():
            pair = compare(tuple(t for t in a if t.group != g),
                           tuple(t for t in b if t.group != g)).total
            assert row.baseline_hits == pair.baseline.counts.tp
            assert row.candidate_hits == pair.candidate.counts.tp
            assert row.references == pair.baseline.counts.tp + pair.baseline.counts.fn
            assert row.baseline_alerts == pair.baseline_negative.false_alerts
            assert row.candidate_alerts == pair.candidate_negative.false_alerts
            assert row.reviewed_negative_ns == pair.baseline_negative.reviewed_negative_ns


def test_inconsistent_groups():
    t = trial("a", "x", True, False)
    c = compare((t,), (t,))
    other = compare((replace(t, predicted=()),), (t,))
    with pytest.raises(ValueError):
        action_group_sensitivity(replace(c, by_group=other.by_group))
    with pytest.raises(ValueError):
        action_group_sensitivity(replace(c, by_group={}))
    bad = replace(c.total.candidate_negative, reviewed_negative_ns=1)
    with pytest.raises(ValueError):
        action_group_sensitivity(replace(c, total=replace(c.total, candidate_negative=bad)))
