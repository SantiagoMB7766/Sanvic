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
