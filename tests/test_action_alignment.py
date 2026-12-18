"""Check alignment before aggregation can hide differences between methods."""
from dataclasses import replace

import pytest

from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trials, evaluate_aligned_actions,
)
from sanvic.temporal import Interval


def trial(name="first", delay=2):
    span = Interval(10, 20)
    return ActionTrial(name, "same", 40, (Interval(0, 30),), (Interval(0, 30),),
                       (ReferenceAction(0, span),), (PredictedAction(0, span, 10 + delay),))


def test_permutations_preserve_delay_order_and_merge_adjacent_review():
    first, second = trial(), trial("second", 7)
    split = replace(first, reviewed=(Interval(0, 15), Interval(15, 30)))
    result = evaluate_aligned_actions({"a": iter([first, second]), "b": iter([second, split])})
    assert result["a"] == result["b"] == evaluate_action_trials([first, second])
    assert result["b"][0].counts.delays_ns == (2, 7)


@pytest.mark.parametrize("changes", [
    {"session": "other"}, {"group": "other"}, {"duration_ns": 41},
    {"reviewed": (Interval(1, 31),)},
    {"reviewed": (Interval(0, 21), Interval(22, 31))},
    {"reference": (ReferenceAction(1, Interval(10, 20)),)},
    {"reference": (ReferenceAction(0, Interval(11, 21)),)},
])
def test_equal_support_does_not_prove_alignment(changes):
    original = trial()
    with pytest.raises(ValueError, match="Unmatched"):
        evaluate_aligned_actions({"a": [original], "b": [replace(original, **changes)]})


def test_swapped_labels_inside_one_group_preserve_aggregate_but_fail_alignment():
    x = replace(trial(), predicted=())
    y = replace(x, session="second", reference=(ReferenceAction(1, Interval(10, 20)),))
    swapped = [replace(x, reference=y.reference), replace(y, reference=x.reference)]
    assert evaluate_action_trials([x, y]) == evaluate_action_trials(swapped)
    with pytest.raises(ValueError, match="Unmatched"):
        evaluate_aligned_actions({"a": [x, y], "b": swapped})


@pytest.mark.parametrize("methods", [
    {}, {"a": [trial()]}, {"a": [], "b": []}, {"a": [trial()], "b": [trial(), trial()]},
    {"a": [trial(), trial()], "b": [trial()]},
    {"a": [trial(), trial("second")], "b": [trial()]},
    {"a": [trial()], "b": [trial()], "c": [trial(), trial("extra")]},
])
def test_missing_extra_or_duplicate_sessions(methods):
    with pytest.raises(ValueError):
        evaluate_aligned_actions(methods)


def test_observation_loss_is_a_result_and_iou_policy_is_shared():
    x = replace(trial(), predicted=(PredictedAction(0, Interval(10, 16), 12),))
    lost = replace(x, observed=(), predicted=())
    methods = {"a": [x], "b": [lost]}
    reports = evaluate_aligned_actions(methods)
    assert reports["a"][0].counts.tp == reports["b"][0].counts.fn == 1
    assert reports["b"][0].observed_ns == 0
    strict = evaluate_aligned_actions(methods, iou_numerator=3, iou_denominator=4)
    assert strict["a"][0].counts.fn == strict["b"][0].counts.fn == 1
