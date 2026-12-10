from math import hypot

import pytest

from sanvic.offline_anchor_evaluation import AnchorReference
from sanvic.offline_anchor_review import compare_anchor_reviews
from sanvic.temporal import ObservationRef


def ref(i, session="s", time=None):
    return ObservationRef(session, i*10 if time is None else time, i)


def row(i, state="visible", rectangle=None):
    if state == "visible" and rectangle is None:
        rectangle = (0, 0, 1, 1)
    return AnchorReference(ref(i), state, rectangle)


def compare(schedule, a, b, tol=6):
    return list(compare_anchor_reviews(schedule, a, b, tolerance_px=tol))


@pytest.mark.parametrize("a,b,tol,expected,lower,upper", [
    ((0, 0, 0, 0), (3, 4, 3, 4), 5, "within", 5, 5),
    ((0, 0, 2, 2), (8, 2, 9, 3), 5, "outside", 6, hypot(9, 3)),
    ((0, 0, 4, 4), (2, 2, 6, 6), 6, "indeterminate", 0, hypot(6, 6)),
    ((1, 1, 2, 2), (2, 2, 3, 3), 0, "indeterminate", 0, hypot(2, 2)),
    ((0, 0, 1, 1), (7, 0, 8, 1), 6, "indeterminate", 6, hypot(8, 1)),
])
def test_exact_bounds_and_swap(a, b, tol, expected, lower, upper):
    for first, second in ((a, b), (b, a)):
        result, = compare([ref(0)], [row(0, rectangle=first)], [row(0, rectangle=second)], tol)
        assert result.outcome == expected
        assert result.lower_px == pytest.approx(lower)
        assert result.upper_px == pytest.approx(upper)


def test_sparse_reviews_preserve_every_opportunity():
    schedule = [ref(i) for i in range(7)]
    a = [row(1), row(3, "unknown"), row(4, "absent"), row(5, "occluded"), row(6)]
    b = [row(2), row(3), row(4, "absent"), row(5, "absent"), row(6)]
    results = compare(iter(schedule), iter(a), iter(b))
    assert [r.ref for r in results] == schedule
    assert [r.outcome for r in results] == ["missing_both", "missing_b", "missing_a",
        "unknown", "same_nonvisible", "state_disagreement", "within"]
    assert all(r.lower_px is None and r.upper_px is None for r in results[:-1])
    assert results[3].state_a == "unknown" and results[3].state_b == "visible"


@pytest.mark.parametrize("schedule,a,b", [
    ([ref(0)], [row(1)], []),
    ([ref(0), ref(2)], [row(1)], []),
    ([ref(0), ref(1)], [row(1), row(0)], []),
    ([ref(0), ref(1)], [], [row(0), row(0)]),
    ([ref(0)], [AnchorReference(ref(0, "other"), "unknown")], []),
    ([ref(0)], [AnchorReference(ref(0, time=1), "unknown")], []),
    ([ref(0), ref(0)], [], []),
    ([ref(0), ref(1, "other")], [], []),
    ([ref(1), ref(2, time=0)], [], []),
    ([], [row(0)], []),
    ([ref(0)], [None], []),
])
def test_reject_invalid_schedule_or_review(schedule, a, b):
    with pytest.raises(ValueError):
        compare(schedule, a, b)


@pytest.mark.parametrize("tol", [-1, True, float("nan"), float("inf"), 1e6+1])
def test_reject_invalid_tolerance(tol):
    with pytest.raises(ValueError):
        compare([], [], [], tol)


def test_empty_and_tied_timestamps():
    assert compare([], [], []) == []
    schedule = [ref(0), ref(1, time=0)]
    assert [r.ref for r in compare(schedule, [], [])] == schedule
