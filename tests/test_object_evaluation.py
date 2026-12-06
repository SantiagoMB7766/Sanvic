import json
import math

import pytest

from sanvic.object_evaluation import (
    Box,
    Counts,
    ObjectBox,
    ObjectEvaluator,
    ObjectPrediction,
    box_iou,
)


def obj(class_id=0, box=None):
    return ObjectBox(class_id, box or Box(0, 0, 1, 1))


def pred(class_id=0, box=None, score=0.9):
    return ObjectPrediction(obj(class_id, box), score)


def test_known_iou_and_boundary():
    assert box_iou(Box(0, 0, 0.5, 1), Box(0.25, 0, 0.75, 1)) == pytest.approx(1 / 3)
    assert box_iou(Box(0, 0, 0.5, 1), Box(0.5, 0, 1, 1)) == 0


def test_tiny_boxes_do_not_underflow_area_ratio():
    tiny = Box(0, 0, 1e-300, 1e-300)
    assert box_iou(tiny, tiny) == 1
    assert box_iou(tiny, Box(0, 0, 5e-301, 1e-300)) == 0.5


@pytest.mark.parametrize(
    "coords",
    [
        (0, 0, 0, 1),
        (-1, 0, 1, 1),
        (0, 0, 2, 1),
        (0, 0, math.nan, 1),
        (0, 0, 1, math.inf),
    ],
)
def test_bad_box(coords):
    with pytest.raises(ValueError):
        Box(*coords)


def test_augmenting_path_avoids_greedy_miss():
    # Same counterexample as temporal evaluation, embedded along the x axis.
    evaluator = ObjectEvaluator(min_iou=0.3)
    evaluator.update(
        [obj(box=Box(0, 0, 2 / 3, 1)), obj(box=Box(1 / 3, 0, 1, 1))],
        [pred(box=Box(0, 0, 0.8, 1)), pred(box=Box(0, 0, 4 / 15, 1))],
    )
    assert evaluator.summary()["micro"]["true_positives"] == 2


def test_duplicates_wrong_class_and_omissions():
    evaluator = ObjectEvaluator()
    evaluator.update([obj(0), obj(1)], [pred(0), pred(0), pred(2)])
    result = evaluator.summary()["micro"]
    assert (
        result["true_positives"],
        result["false_positives"],
        result["false_negatives"],
    ) == (1, 2, 1)
    assert result["precision"] == pytest.approx(1 / 3)
    assert result["recall"] == 0.5
    assert result["f1"] == 0.4


def test_no_cross_frame_matching_and_skipped_frame_counts_as_miss():
    evaluator = ObjectEvaluator()
    evaluator.update([obj()], [])
    evaluator.update([], [pred()])
    result = evaluator.summary()
    assert result["frames_evaluated"] == 2
    assert result["micro"]["true_positives"] == 0
    assert result["micro"]["false_positives"] == result["micro"]["false_negatives"] == 1


def test_thresholds_are_inclusive():
    evaluator = ObjectEvaluator(min_iou=0.5, score_threshold=0.5)
    evaluator.update(
        [obj()], [pred(box=Box(0, 0, 0.5, 1), score=0.5), pred(1, score=0.49)]
    )
    assert evaluator.summary()["micro"] == Counts(1, 0, 0).as_dict()


def test_undefined_ratios_and_micro_weighting():
    assert Counts().precision is Counts().recall is Counts().f1 is None
    evaluator = ObjectEvaluator()
    evaluator.update([obj(0), obj(1)], [pred(0), pred(0), pred(0)])
    summary = evaluator.summary()
    assert summary["micro"]["precision"] == pytest.approx(1 / 3)
    assert summary["per_class"]["1"]["precision"] is None
    assert summary["per_class"]["1"]["recall"] == 0
    json.dumps(summary, allow_nan=False)
    summary["per_class"].clear()
    assert len(evaluator.summary()["per_class"]) == 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_iou": 0},
        {"min_iou": math.nan},
        {"score_threshold": math.inf},
        {"num_classes": True},
        {"num_classes": 1001},
        {"max_boxes_per_frame": 0},
    ],
)
def test_bad_configuration(kwargs):
    with pytest.raises(ValueError):
        ObjectEvaluator(**kwargs)


def test_rejected_frame_preserves_counts():
    evaluator = ObjectEvaluator(num_classes=2, max_boxes_per_frame=1)
    evaluator.update([obj()], [pred()])
    before = evaluator.summary()
    for actual, predicted in [
        ([obj(2)], []),
        ([], [pred(2)]),
        ([obj(), obj()], []),
        ([None], []),
    ]:
        with pytest.raises(ValueError):
            evaluator.update(actual, predicted)
        assert evaluator.summary() == before


def test_stream_only_retains_counts():
    evaluator = ObjectEvaluator()
    for _ in range(5000):
        evaluator.update([obj()], [pred()])
    assert evaluator.frames == 5000
    assert evaluator.summary()["micro"]["true_positives"] == 5000
    assert len(evaluator._counts) == 1


@pytest.mark.parametrize("class_id", [-1, True, 1.5])
def test_invalid_class(class_id):
    with pytest.raises(ValueError):
        obj(class_id)


@pytest.mark.parametrize("score", [-1, 1.1, math.nan, math.inf])
def test_invalid_score(score):
    with pytest.raises(ValueError):
        pred(score=score)


def test_disjoint_tiny_boxes_do_not_divide_by_zero():
    assert box_iou(Box(0, 0, 1e-300, 1e-300), Box(0.5, 0.5, 0.6, 0.6)) == 0


def test_merge_sums_counts_instead_of_averaging_session_ratios():
    first, second, combined = (ObjectEvaluator() for _ in range(3))
    first.update([obj()], [pred()])
    second.update([obj(), obj(1)], [pred(1), pred(1), pred(2)])
    combined.update([obj()], [pred()])
    combined.update([obj(), obj(1)], [pred(1), pred(1), pred(2)])
    before = second.summary()
    first.merge(second)
    assert first.summary() == combined.summary()
    assert first.summary()["micro"]["precision"] == 0.5
    assert second.summary() == before
    first.merge(ObjectEvaluator())
    assert first.summary() == combined.summary()


@pytest.mark.parametrize(
    "other",
    [
        None,
        ObjectEvaluator(min_iou=0.6),
        ObjectEvaluator(score_threshold=0.5),
        ObjectEvaluator(num_classes=2),
        ObjectEvaluator(max_boxes_per_frame=1),
    ],
)
def test_merge_rejects_configuration_mismatch_before_mutation(other):
    evaluator = ObjectEvaluator()
    evaluator.update([obj()], [pred()])
    before = evaluator.summary()
    with pytest.raises(ValueError):
        evaluator.merge(other)
    with pytest.raises(ValueError):
        evaluator.merge(evaluator)
    assert evaluator.summary() == before
