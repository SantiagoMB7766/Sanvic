from itertools import product
import random

import pytest

from sanvic.evaluation import _maximum_matching
from sanvic.object_evaluation import Box, box_iou
from sanvic.offline_spatial_budget import spatial_curve

A = Box(0, 0, .5, 1)
B = Box(.5, 0, 1, 1)
BOTH = Box(0, 0, 1, 1)


def brute(edges):
    # Enumerate reachable target subsets, independently of augmenting paths.
    masks = {0}
    for neighbors in edges:
        masks |= {m | (1 << j) for m in masks for j in neighbors if not m & (1 << j)}
    return max(m.bit_count() for m in masks)


def test_all_four_by_three_graphs_preserve_prefix_counts():
    for graph in product(range(8), repeat=4):
        edges = [[j for j in range(3) if v & (1 << j)] for v in graph]
        hits = _maximum_matching(edges)
        for k in range(1, 5):
            assert sum(i < k for i in hits) == brute(edges[:k])


def test_reassignment_duplicates_and_incomplete_labels():
    rows = spatial_curve((A, B), (BOTH, A, A), budgets=(1, 2, 3, 10), min_iou=.5)
    assert [r.matched for r in rows] == [1, 2, 2, 2]
    assert [r.missed for r in rows] == [1, 0, 0, 0]
    assert rows[-1].offered == 3 and rows[-1].unadjudicated == 1
    assert all(r.false_positives is None for r in rows)


def test_missing_empty_negative_and_partial():
    def score(targets, proposals, exhaustive=True):
        return spatial_curve(targets, proposals, budgets=(3,), min_iou=.5, exhaustive=exhaustive)[0]
    missing, empty = score((A,), None), score((A,), ())
    assert missing.omitted and missing.false_positives is None
    assert not empty.omitted and empty.false_positives == 0
    assert missing.missed == empty.missed == 1
    assert score((), (A, B)).false_positives == 2
    assert score((), (A, B), False).unadjudicated == 2
    assert score((A,), (A, A)).false_positives == 1


def test_generated_prefixes():
    rng = random.Random(51)
    pool = [Box(i/8, 0, j/8, 1) for i in range(8) for j in range(i+1, 9)]
    for _ in range(100):
        targets, ranked = (tuple(rng.choices(pool, k=k)) for k in (6, 8))
        for t in (.1, .5, .75, 1):
            edges = [[i for i, b in enumerate(targets) if box_iou(p, b) >= t] for p in ranked]
            for row in spatial_curve(targets, ranked, budgets=(1, 3, 5, 8), min_iou=t):
                assert row.matched == brute(edges[:row.budget])


def test_sparse_and_dense_limit():
    boxes = tuple(Box(i/256, 0, (i+1)/256, 1) for i in range(256))
    for group in (boxes, (A,)*256):
        rows = spatial_curve(group, group[::-1], budgets=(1, 3, 64, 256), min_iou=1)
        assert all(r.matched == r.budget for r in rows)


@pytest.mark.parametrize('bad', [
    dict(budgets=()), dict(budgets=(1, 1)), dict(budgets=(3, 2)), dict(budgets=(True,)),
    dict(budgets=(257,)), dict(budgets=(0,)), dict(min_iou=0), dict(min_iou=float('nan')),
    dict(min_iou=True), dict(exhaustive=1), dict(ranked=(A,)*257), dict(targets=(A,)*257),
    dict(targets=None), dict(ranked=(A, None)), dict(ranked=[]),
])
def test_bad_profiles(bad):
    with pytest.raises(ValueError):
        spatial_curve(**(dict(targets=(A,), ranked=(B,), budgets=(3,), min_iou=.5) | bad))
