import pytest
from sanvic.evaluation import Interval, evaluate_events, temporal_iou


def test_temporal_iou():
    assert temporal_iou(Interval(0, 3), Interval(1, 4)) == 0.5
    assert temporal_iou(Interval(0, 1), Interval(1, 2)) == 0


def test_duplicates_and_misses():
    metrics = evaluate_events([Interval(1, 4), Interval(8, 10)],
                              [Interval(2, 4), Interval(2, 4)], 12)
    assert (metrics.true_positives, metrics.false_positives, metrics.false_negatives) == (1, 1, 1)
    assert metrics.precision == metrics.recall == 0.5
    assert metrics.mean_late_start_seconds == 1
    assert metrics.false_positives_per_hour == 300


def test_empty_observation():
    result = evaluate_events([], [], 3600)
    assert result.precision is result.recall is result.mean_late_start_seconds is None
    assert result.false_positives_per_hour == 0


@pytest.mark.parametrize('start,end', [(-1, 1), (2, 2), (3, 1), (0, float('inf'))])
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
    assert (metrics.true_positives, metrics.false_positives, metrics.false_negatives) == (2, 0, 0)
    assert metrics.precision == metrics.recall == 1
    assert evaluate_events(reference[::-1], predicted[::-1], 15).true_positives == 2


def test_disjoint_intervals():
    metrics = evaluate_events([Interval(0, 1)], [Interval(1, 2)], 2)
    assert (metrics.true_positives, metrics.false_positives, metrics.false_negatives) == (0, 1, 1)
    assert metrics.mean_late_start_seconds is None


@pytest.mark.parametrize('threshold', [0, -0.5, 1.01, float('nan'), float('inf')])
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
