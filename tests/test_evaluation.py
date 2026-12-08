import pytest
from sanvic.evaluation import Interval, evaluate_events, temporal_iou


def test_temporal_iou():
    assert temporal_iou(Interval(0, 3), Interval(1, 4)) == 0.5
    assert temporal_iou(Interval(0, 1), Interval(1, 2)) == 0


def test_duplicates_and_misses():
    metrics = evaluate_events(
        [Interval(1, 4), Interval(8, 10)], [Interval(2, 4), Interval(2, 4)], 12
    )
    assert (
        metrics.true_positives,
        metrics.false_positives,
        metrics.false_negatives,
    ) == (1, 1, 1)
    assert metrics.precision == metrics.recall == 0.5
    assert metrics.mean_late_start_seconds == 1
    assert metrics.false_positives_per_hour == 300


def test_empty_observation():
    result = evaluate_events([], [], 3600)
    assert result.precision is result.recall is result.mean_late_start_seconds is None
    assert result.false_positives_per_hour == 0


@pytest.mark.parametrize("start,end", [(-1, 1), (2, 2), (3, 1), (0, float("inf"))])
def test_bad_intervals(start, end):
    with pytest.raises(ValueError):
        Interval(start, end)


def test_outside_duration():
    with pytest.raises(ValueError):
        evaluate_events([Interval(0, 4)], [], 3)


def test_overlapping_events_need_augmenting_path():
    # Greedy highest IoU would pair reference 0 with prediction 0 and stop.
    reference = [Interval(0, 10), Interval(5, 15)]
    predicted = [Interval(0, 12), Interval(0, 4)]
    metrics = evaluate_events(reference, predicted, 15)
    assert (
        metrics.true_positives,
        metrics.false_positives,
        metrics.false_negatives,
    ) == (2, 0, 0)
    assert metrics.precision == metrics.recall == 1
    assert evaluate_events(reference[::-1], predicted[::-1], 15).true_positives == 2


def test_disjoint_intervals():
    metrics = evaluate_events([Interval(0, 1)], [Interval(1, 2)], 2)
    assert (
        metrics.true_positives,
        metrics.false_positives,
        metrics.false_negatives,
    ) == (0, 1, 1)
    assert metrics.mean_late_start_seconds is None


@pytest.mark.parametrize("threshold", [0, -0.5, 1.01, float("nan"), float("inf")])
def test_invalid_threshold(threshold):
    with pytest.raises(ValueError):
        evaluate_events([], [], 10, threshold)


def test_matching_against_exhaustive_small_graphs():
    from itertools import product
    from sanvic.evaluation import _maximum_matching

    # Every bipartite graph on 3+3 vertices; independent exhaustive oracle.
    for edges in product((False, True), repeat=9):
        adjacency = [[j for j in range(3) if edges[i * 3 + j]] for i in range(3)]
        expected = 0
        for choices in product(range(-1, 3), repeat=3):
            used = [j for j in choices if j >= 0]
            if len(set(used)) == len(used) and all(
                j == -1 or j in adjacency[i] for i, j in enumerate(choices)
            ):
                expected = max(expected, len(used))
        actual = _maximum_matching(adjacency)
        assert len(actual) == expected
        assert len(set(actual.values())) == len(actual)
        assert all(j in adjacency[i] for i, j in actual.items())


def test_long_augmenting_path_without_recursion():
    from sanvic.evaluation import _maximum_matching

    size = 1200
    adjacency = [[i, i + 1] for i in range(size - 1)] + [[0]]
    matching = _maximum_matching(adjacency)
    assert len(matching) == size
    assert len(set(matching.values())) == size


@pytest.mark.parametrize(
    "a,b",
    [
        ((0, 1e308), (0, 1e308)),
        ((0, 1e308), (5e307, 1.5e308)),
        ((0, 1e308), (1e308, 1.7e308)),
        ((0, 5e-324), (0, 5e-324)),
        ((0, 1e-300), (5e-301, 1.5e-300)),
        ((0, 1e-200), (0, 1e200)),
        ((1e308, 1.5e308), (1e308, 1.5e308)),
        ((0.1, 0.3), (0.2, 0.4)),
    ],
)
def test_temporal_iou_matches_exact_rational_oracle(a, b):
    from fractions import Fraction

    a0, a1, b0, b1 = map(Fraction, (*a, *b))
    overlap = max(Fraction(0), min(a1, b1) - max(a0, b0))
    expected = float(overlap / (a1 - a0 + b1 - b0 - overlap))
    actual = temporal_iou(Interval(*a), Interval(*b))
    assert actual == pytest.approx(expected, rel=1e-14, abs=0)
    assert actual == temporal_iou(Interval(*b), Interval(*a))
    assert 0 <= actual <= 1


def test_huge_identical_events_are_still_matched():
    result = evaluate_events([Interval(0, 1e308)], [Interval(0, 1e308)], 1e308)
    assert result.true_positives == 1
    assert result.false_positives == result.false_negatives == 0
    assert result.precision == result.recall == 1


@pytest.mark.parametrize("duration", [5e-324, 1e-305])
def test_unrepresentable_hourly_rate_is_rejected_explicitly(duration):
    with pytest.raises(ValueError, match="finite numeric range"):
        evaluate_events([], [Interval(0, duration)], duration)


def test_tiny_duration_without_false_positives_and_finite_extreme_rate():
    from dataclasses import asdict
    import json

    result = evaluate_events([Interval(0, 5e-324)], [Interval(0, 5e-324)], 5e-324)
    assert result.false_positives_per_hour == 0
    json.dumps(asdict(result), allow_nan=False)
    result = evaluate_events([], [Interval(0, 1e-304)], 1e-304)
    assert result.false_positives_per_hour == pytest.approx(3.6e307)


@pytest.mark.parametrize(
    "adjacency, expected",
    [
        ([[], [], []], []),
        ([[1], [], [2]], [(0, 1), (2, 2)]),
        ([[0, 1], [0, 2]], [(0, 0), (1, 2)]),
        ([[0, 1], [0]], [(0, 1), (1, 0)]),
        ([[0], [0], [0]], [(0, 0)]),
        ([[0, 1], [0, 0]], [(0, 1), (1, 0)]),
        ([[2, 1], [2, 1], [2]], [(0, 2), (1, 1)]),
    ],
)
def test_matching_preserves_order_and_augmenting_paths(adjacency, expected):
    from sanvic.evaluation import _maximum_matching

    assert list(_maximum_matching(adjacency).items()) == expected


@pytest.mark.parametrize(
    "adjacency, expected",
    [
        ([[0, 1], [1, 0], [0, 1], [1, 0]], [(0, 0), (1, 1)]),
        ([[0, 1], [1, 0], [0], [0, 2, 3], [2]],
         [(0, 0), (1, 1), (3, 3), (4, 2)]),
        ([[0, 1], [1, 0], [0], [2, 3], [0, 2], [1, 3]],
         [(0, 0), (1, 1), (3, 3), (4, 2)]),
        ([[0, 0], [0, 0], [0, 1], [1, 2], [1]],
         [(0, 0), (2, 1), (3, 2)]),
        ([[0, 1, 2], [0, 1], [0], [1]], [(0, 2), (1, 1), (2, 0)]),
    ],
)
def test_closed_region_does_not_change_later_matching(adjacency, expected):
    from sanvic.evaluation import _maximum_matching

    assert list(_maximum_matching(adjacency).items()) == expected


@pytest.mark.parametrize("threshold", [0.1, 0.3, 0.5, 1.0])
def test_sweep_preserves_exact_order_for_sparse_unsorted_intervals(threshold):
    import random
    from sanvic.evaluation import _direct_adjacency, _event_adjacency, _maximum_matching

    rng = random.Random(20261209)
    for _ in range(20):
        reference = [Interval(i * 4, i * 4 + rng.choice((1, 2, 4))) for i in range(100)]
        predicted = [Interval(i * 4 + rng.choice((0, 1, 2)), i * 4 + 4)
                     for i in range(100)]
        # Repeated identical intervals and endpoint ties are intentional.
        reference.extend(reference[:5])
        predicted.extend(predicted[:5])
        rng.shuffle(reference)
        rng.shuffle(predicted)
        old = _direct_adjacency(reference, predicted, threshold)
        new = _event_adjacency(reference, predicted, threshold)
        assert new == old
        assert list(_maximum_matching(new).items()) == list(_maximum_matching(old).items())


def test_sparse_sweep_only_computes_iou_for_positive_overlap(monkeypatch):
    import sanvic.evaluation as module

    reference = [Interval(i * 3, i * 3 + 1) for i in range(100)]
    predicted = [Interval(i * 3 + 1, i * 3 + 2) for i in range(100)]
    def unexpected(*args):
        raise AssertionError("Touching intervals have no positive overlap")
    monkeypatch.setattr(module, "temporal_iou", unexpected)
    result = module.evaluate_events(reference, predicted, 300)
    assert (result.true_positives, result.false_positives, result.false_negatives) == (0, 100, 100)


def test_dense_sweep_preserves_direct_path(monkeypatch):
    import sanvic.evaluation as module

    refs = [Interval(0, 1)] * 100
    preds = [Interval(0, 1)] * 100
    original = module._direct_adjacency
    calls = []
    def spy(*args):
        calls.append(True)
        return original(*args)
    monkeypatch.setattr(module, "_direct_adjacency", spy)
    assert module.evaluate_events(refs, preds, 1).true_positives == 100
    assert calls == [True]
