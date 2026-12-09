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


def test_empty_sides_keep_class_counts_coverage_and_filtered_predictions():
    evaluator = ObjectEvaluator()
    evaluator.update([obj(0)] * 500, [])
    evaluator.update([], [pred(1)] * 500)
    evaluator.update([obj(2)] * 500, [pred(2, score=0.1)] * 500)
    evaluator.update([], [])
    result = evaluator.summary()
    assert result["frames_evaluated"] == 4
    assert result["micro"] == Counts(0, 500, 1000).as_dict()
    assert result["per_class"] == {"0": Counts(0, 0, 500).as_dict(),
        "1": Counts(0, 500, 0).as_dict(), "2": Counts(0, 0, 500).as_dict()}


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


def test_small_random_frames_against_independent_exhaustive_matching_oracle():
    from fractions import Fraction
    from itertools import product
    import random

    rng = random.Random(731)
    for _ in range(30):
        reference = []
        for _ in range(4):
            x, y = rng.randrange(5), rng.randrange(5)
            reference.append(
                obj(rng.randrange(2), Box(x / 8, y / 8, (x + 3) / 8, (y + 3) / 8))
            )
        predicted = [
            ObjectPrediction(rng.choice(reference), rng.choice((0.2, 0.4, 0.9)))
            for _ in range(4)
        ]
        edges = []
        for actual in reference:
            row = []
            for candidate in predicted:
                a, b = actual.box, candidate.object.box
                ax1, ay1, ax2, ay2 = map(Fraction, (a.x1, a.y1, a.x2, a.y2))
                bx1, by1, bx2, by2 = map(Fraction, (b.x1, b.y1, b.x2, b.y2))
                intersection = max(0, min(ax2, bx2) - max(ax1, bx1)) * max(
                    0, min(ay2, by2) - max(ay1, by1)
                )
                union = (
                    (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - intersection
                )
                row.append(
                    actual.class_id == candidate.object.class_id
                    and candidate.score >= 0.4
                    and intersection / union >= Fraction(1, 4)
                )
            edges.append(row)
        expected = 0
        for choices in product(range(-1, 4), repeat=4):
            used = [j for j in choices if j >= 0]
            if len(set(used)) == len(used) and all(
                j < 0 or edges[i][j] for i, j in enumerate(choices)
            ):
                expected = max(expected, len(used))
        evaluator = ObjectEvaluator(min_iou=0.25, score_threshold=0.4)
        evaluator.update(reference, predicted)
        summary = evaluator.summary()["micro"]
        assert summary["true_positives"] == expected
        assert summary["false_negatives"] == 4 - expected
        assert (
            summary["false_positives"]
            == sum(p.score >= 0.4 for p in predicted) - expected
        )


def rational_iou(a, b):
    """Independent exact areas on the supplied binary floating-point endpoints."""
    from fractions import Fraction

    ax, ay, ar, ab = map(Fraction, (a.x1, a.y1, a.x2, a.y2))
    bx, by, br, bb = map(Fraction, (b.x1, b.y1, b.x2, b.y2))
    intersection = max(0, min(ar, br) - max(ax, bx)) * max(0, min(ab, bb) - max(ay, by))
    return intersection / ((ar - ax) * (ab - ay) + (br - bx) * (bb - by) - intersection)


@pytest.mark.parametrize('scale', [.25, 1e-150, 1e-300, math.ulp(0.) * 16])
def test_scaled_overlap_and_separation_against_exact_rational_areas(scale):
    boxes = [
        Box(0., 0., scale, scale),
        Box(scale / 2, 0., scale * 1.5, scale),
        Box(0., scale / 2, scale, scale * 1.5),
        Box(scale, 0., scale * 2, scale),
        Box(0., scale, scale, scale * 2),
        Box(scale * 2, scale * 2, scale * 3, scale * 3),
    ]
    for a in boxes:
        for b in boxes:
            expected = float(rational_iou(a, b))
            actual = box_iou(a, b)
            assert actual == pytest.approx(expected, rel=2e-15, abs=0)
            assert 0 <= actual <= 1 and actual == box_iou(b, a)


@pytest.mark.parametrize('edge', [math.nextafter(.5, 0), .5, math.nextafter(.5, 1)])
def test_one_ulp_overlap_touch_and_gap_are_not_conflated(edge):
    a, b = Box(0., 0., .5, 1.), Box(edge, 0., 1., 1.)
    expected = float(rational_iou(a, b))
    assert box_iou(a, b) == pytest.approx(expected, rel=2e-15, abs=0)
    if edge < .5:
        assert box_iou(a, b) > 0
        evaluator = ObjectEvaluator(min_iou=box_iou(a, b))
        evaluator.update([obj(box=a)], [pred(box=b)])
        assert evaluator.summary()['micro']['true_positives'] == 1
    else:
        assert box_iou(a, b) == 0


def test_rectangles_with_random_scales_match_independent_rational_oracle():
    import random

    rng = random.Random(20261207)
    boxes = []
    for i in range(60):
        scale = (1., 1e-150, 1e-300)[i % 3]
        x1, x2 = sorted(rng.sample(range(1, 128), 2))
        y1, y2 = sorted(rng.sample(range(1, 128), 2))
        boxes.append(Box(x1 / 256 * scale, y1 / 256 * scale,
                         x2 / 256 * scale, y2 / 256 * scale))
    for a in boxes:
        for b in boxes:
            expected = float(rational_iou(a, b))
            actual = box_iou(a, b)
            assert abs(actual - expected) <= max(4 * math.ulp(expected), expected * 3e-15)


def test_sparse_disjoint_dense_and_skipped_updates_keep_all_error_counts():
    n = 64
    reference = [obj(0, Box(i / 128, 0, (i + .5) / 128, .25)) for i in range(n)]
    shifted = [pred(0, Box(i / 128, .5, (i + .5) / 128, .75)) for i in range(n)]
    evaluator = ObjectEvaluator()
    evaluator.update(reference, shifted)
    evaluator.update(reference, [ObjectPrediction(o, .9) for o in reversed(reference)])
    evaluator.update([obj()] * n, [pred()] * n)
    evaluator.update(reference, [])
    result = evaluator.summary()
    assert result['frames_evaluated'] == 4
    assert result['micro'] == Counts(2 * n, n, 2 * n).as_dict()


@pytest.mark.parametrize("scale", [1e-160, 1e-170, 1e-200, 1e-300, math.ulp(0.) * 4])
def test_anisotropic_boxes_preserve_representable_iou_and_threshold(scale):
    a, b = Box(0., 0., 1., scale), Box(0., 0., scale, 1.)
    expected = float(rational_iou(a, b))
    actual = box_iou(a, b)
    assert expected > 0
    assert actual == pytest.approx(expected, rel=2e-15, abs=0)
    assert actual == box_iou(b, a)
    for threshold, counts in (
        (expected, Counts(1, 0, 0)),
        (math.nextafter(expected, math.inf), Counts(0, 1, 1)),
        (.5, Counts(0, 1, 1)),
    ):
        evaluator = ObjectEvaluator(min_iou=threshold)
        evaluator.update([obj(box=a)], [pred(box=b)])
        assert evaluator.summary()["micro"] == counts.as_dict()


def test_mixed_axis_exponents_against_exact_rational_oracle():
    import random

    rng = random.Random(822)
    exponents = [0, -1, -50, -500, -530, -600, -900, -1060]
    for _ in range(400):
        w, h, u, v = [math.ldexp(1., rng.choice(exponents)) for _ in range(4)]
        a, b = Box(0., 0., w, h), Box(0., 0., u, v)
        expected = float(rational_iou(a, b))
        actual = box_iou(a, b)
        assert 0 <= actual <= 1 and actual == box_iou(b, a)
        assert abs(actual - expected) <= max(4 * math.ulp(expected), expected * 3e-15)


@pytest.mark.parametrize("scale", [1e-160, 1e-170, 1e-200, 1e-300, math.ulp(0.) * 4])
def test_shifted_anisotropic_boxes_preserve_overlap_and_touching_boundary(scale):
    a, b = Box(0., scale, 1., 2 * scale), Box(scale, 0., 2 * scale, 1.)
    expected = float(rational_iou(a, b))
    assert expected > 0
    assert box_iou(a, b) == pytest.approx(expected, rel=2e-15, abs=0)
    assert box_iou(a, b) == box_iou(b, a)
    assert box_iou(a, Box(scale, 2 * scale, 2 * scale, 1.)) == 0



@pytest.mark.parametrize("scale", [1., 1e-300, math.ulp(0.)])
@pytest.mark.parametrize("size", [1, 64, 500])
def test_equal_class_boxes_skip_graph_even_at_unit_iou(monkeypatch, scale, size):
    def unexpected(*args):
        raise AssertionError("Equal ordered boxes do not require IoU or matching")
    monkeypatch.setattr("sanvic.object_evaluation.box_iou", unexpected)
    monkeypatch.setattr("sanvic.object_evaluation._maximum_matching", unexpected)
    refs = [obj(0, Box(0., 0., scale, scale)) for _ in range(size)]
    preds = [pred(0, Box(0., 0., scale, scale), score=.4) for _ in range(size)]
    evaluator = ObjectEvaluator(min_iou=1., score_threshold=.4)
    evaluator.update(refs, preds)
    assert evaluator.summary()["micro"] == Counts(size, 0, 0).as_dict()


def test_equal_fast_path_follows_class_and_score_filtering(monkeypatch):
    def unexpected(*args):
        raise AssertionError("Filtered equal classes do not require a graph")
    monkeypatch.setattr("sanvic.object_evaluation.box_iou", unexpected)
    evaluator = ObjectEvaluator(min_iou=1., score_threshold=.4)
    evaluator.update([obj(0), obj(1), obj(2)],
                     [pred(1), pred(0), pred(2, score=.39), pred(3)])
    assert evaluator.summary()["per_class"] == {
        "0": Counts(1, 0, 0).as_dict(), "1": Counts(1, 0, 0).as_dict(),
        "2": Counts(0, 0, 1).as_dict(), "3": Counts(0, 1, 0).as_dict(),
    }


@pytest.mark.parametrize("variant", ["shifted", "extra", "different_multiplicity"])
def test_nonidentical_class_boxes_still_use_general_matching(monkeypatch, variant):
    import sanvic.object_evaluation as module

    first, second = Box(0, 0, .4, 1), Box(.6, 0, 1, 1)
    actual = [obj(0, first), obj(0, second)]
    candidates = {
        "different_multiplicity": [pred(0, first), pred(0, first)],
        "shifted": [pred(0, Box(.1, 0, .5, 1)), pred(0, second)],
        "extra": [pred(0, first), pred(0, second), pred(0, first)],
    }[variant]
    original = module._maximum_matching
    calls = []

    def spy(adjacency):
        calls.append(adjacency)
        return original(adjacency)

    monkeypatch.setattr(module, "_maximum_matching", spy)
    evaluator = ObjectEvaluator()
    evaluator.update(actual, candidates)
    assert len(calls) == 1
    expected = Counts(1, 1, 1) if variant == "different_multiplicity" else Counts(2, int(variant == "extra"), 0)
    assert evaluator.summary()["micro"] == expected.as_dict()


@pytest.mark.parametrize("scale", [1., 1e-300, math.ulp(0.) * 4])
@pytest.mark.parametrize("size", [2, 64, 500])
def test_permuted_multiset_skips_graph_preserves_multiplicity(monkeypatch, scale, size):
    def unexpected(*args):
        raise AssertionError("Equal multisets do not require IoU or matching")
    monkeypatch.setattr("sanvic.object_evaluation.box_iou", unexpected)
    monkeypatch.setattr("sanvic.object_evaluation._maximum_matching", unexpected)
    first, second = Box(0., 0., scale, scale), Box(0., 0., scale / 2, scale)
    refs = [obj(0, first)] * (size - 1) + [obj(0, second)]
    predictions = [ObjectPrediction(o, .4) for o in reversed(refs)]
    evaluator = ObjectEvaluator(min_iou=1., score_threshold=.4)
    evaluator.update(refs, predictions)
    assert evaluator.summary()["micro"] == Counts(size, 0, 0).as_dict()


@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("threshold", [0.01, 0.5, 1.0])
def test_box_sweep_preserves_exact_graph_and_ties(axis, threshold, monkeypatch):
    import sanvic.object_evaluation as module

    def stripe(i, shift=0.0):
        lo, hi = (i + shift) / 128, (i + 0.5 + shift) / 128
        return Box(lo, 0, hi, 1) if axis == "x" else Box(0, lo, 1, hi)

    actual = [stripe(i) for i in range(64)] + [stripe(0)]
    detected = [stripe(i, 0.125) for i in reversed(range(64))] + [
        stripe(0, 0.125), stripe(63, 0.5)
    ]
    expected = module._direct_box_adjacency(actual, detected, threshold)

    def unexpected(*args):
        raise AssertionError("Sparse projections should not use the dense path")

    monkeypatch.setattr(module, "_direct_box_adjacency", unexpected)
    assert module._box_adjacency(actual, detected, threshold) == expected
    evaluator = ObjectEvaluator(min_iou=threshold)
    evaluator.update([obj(box=b) for b in actual], [pred(box=b) for b in detected])
    tp = len(module._maximum_matching(expected))
    assert evaluator.summary()["micro"] == Counts(
        tp, len(detected) - tp, len(actual) - tp
    ).as_dict()


def test_box_sweep_dense_fallback_matches_original(monkeypatch):
    import sanvic.object_evaluation as module

    actual = [Box(0, 0, 0.8 + i / 1000, 1) for i in range(64)]
    detected = [Box(0, 0, 0.85 + i / 1000, 1) for i in range(64)]
    direct = module._direct_box_adjacency
    expected = direct(actual, detected, 0.5)
    calls = []

    def spy(*args):
        calls.append(True)
        return direct(*args)

    monkeypatch.setattr(module, "_direct_box_adjacency", spy)
    assert module._box_adjacency(actual, detected, 0.5) == expected
    assert calls == [True]


def test_box_sweep_subnormal_touch_and_duplicates():
    import sanvic.object_evaluation as module

    step = math.ulp(0.0)
    actual = [Box(i * 4 * step, 0, (i * 4 + 2) * step, 1) for i in range(64)]
    detected = [Box(i * 4 * step, 0, (i * 4 + 1) * step, 1) for i in range(64)]
    detected += [actual[0], Box(2 * step, 0, 3 * step, 1)]
    for threshold in (0.5, 1.0):
        assert module._box_adjacency(actual, detected, threshold) == (
            module._direct_box_adjacency(actual, detected, threshold)
        )


def test_box_sweep_random_graphs_against_pairwise_reference():
    import random
    import sanvic.object_evaluation as module

    rng = random.Random(39)

    def boxes(n, width):
        result = []
        for _ in range(n):
            x, y = rng.randrange(256 - width), rng.randrange(256 - width)
            result.append(Box(x / 256, y / 256, (x + width) / 256, (y + width) / 256))
        return result

    for i in range(40):
        actual = boxes(64 + i % 7, (2, 16, 96)[i % 3])
        detected = boxes(70, (2, 16, 96)[i % 3])
        threshold = (0.01, 0.25, 0.5, 1.0)[i % 4]
        assert module._box_adjacency(actual, detected, threshold) == (
            module._direct_box_adjacency(actual, detected, threshold)
        )


@pytest.mark.parametrize("value", [True, False, "0.5", None, 10**400, -(10**400), 0.5j])
def test_invalid_numeric_types_are_value_errors(value):
    with pytest.raises(ValueError):
        Box(0, 0, value, 1)
    with pytest.raises(ValueError):
        Box(value, 0, 1, 1)
    with pytest.raises(ValueError):
        pred(score=value)
    with pytest.raises(ValueError):
        ObjectEvaluator(min_iou=value)
    with pytest.raises(ValueError):
        ObjectEvaluator(score_threshold=value)


@pytest.mark.parametrize("value", [0, 0.0, -0.0, 0.5, 1, 1.0, 5e-324])
def test_valid_unit_number_boundaries(value):
    prediction = pred(score=value)
    evaluator = ObjectEvaluator(score_threshold=value)
    evaluator.update([obj()], [prediction])
    assert evaluator.summary()["micro"] == Counts(1, 0, 0).as_dict()
    if value > 0:
        box = Box(0, 0, value, 1)
        assert box_iou(box, box) == 1
        assert ObjectEvaluator(min_iou=value).min_iou == value
    else:
        with pytest.raises(ValueError):
            ObjectEvaluator(min_iou=value)


@pytest.mark.parametrize("base", [int, float])
def test_numeric_subclasses_rejected_without_invoking_comparison(base):
    class NonNative(base):
        def __le__(self, other):
            raise AssertionError("non-native comparison invoked")

        def __ge__(self, other):
            raise AssertionError("non-native comparison invoked")

    value = NonNative(1)
    with pytest.raises(ValueError):
        pred(score=value)
    with pytest.raises(ValueError):
        Box(0, 0, value, 1)
    with pytest.raises(ValueError):
        ObjectEvaluator(min_iou=value)
    with pytest.raises(ValueError):
        ObjectEvaluator(score_threshold=value)


def test_spoofed_type_equality_does_not_admit_a_non_native_scalar():
    class Spoof(type):
        def __eq__(self, other):
            return other is int

    class Fake(metaclass=Spoof):
        def __le__(self, other):
            return True

        def __ge__(self, other):
            return True

    value = Fake()
    # Equality-based membership would admit this non-native value.
    assert type(value) in (int, float)
    with pytest.raises(ValueError):
        pred(score=value)
    with pytest.raises(ValueError):
        Box(0, 0, value, 1)
    with pytest.raises(ValueError):
        ObjectEvaluator(min_iou=value)
    with pytest.raises(ValueError):
        ObjectEvaluator(score_threshold=value)
