"""Check ambiguity against enumeration, not against the chosen matching order."""

from itertools import product

import pytest

from sanvic.evaluation import _maximum_matching
from sanvic.object_evaluation import (
    Box, ObjectBox, ObjectEvaluator, ObjectPrediction, _matching_support,
)


def _oracle(adjacency):
    best = -1
    union = set()
    intersection = set()

    def visit(i, used, matched):
        nonlocal best, union, intersection
        if i == len(adjacency):
            if len(matched) > best:
                best, union, intersection = len(matched), set(matched), set(matched)
            elif len(matched) == best:
                union |= matched
                intersection &= matched
            return
        visit(i + 1, used, matched)
        for j in adjacency[i]:
            if j not in used:
                visit(i + 1, used | {j}, matched | {i})

    visit(0, set(), set())
    return best, tuple("forced" if i in intersection else "ambiguous" if i in union
                       else "impossible" for i in range(len(adjacency)))


@pytest.mark.parametrize("n,m", [(0, 3), (3, 0), (3, 3), (4, 3), (3, 4)])
def test_all_small_graphs_against_every_maximum_matching(n, m):
    for edges in product((False, True), repeat=n * m):
        adjacency = [[j for j in range(m) if edges[i * m + j]] for i in range(n)]
        matching = _maximum_matching(adjacency)
        count, support = _oracle(adjacency)
        assert len(matching) == count
        assert _matching_support(adjacency, matching) == support


def test_support_keeps_original_order_classes_and_threshold():
    a, b = Box(.1, .1, .2, .2), Box(.7, .7, .8, .8)
    refs = [ObjectBox(39, a), ObjectBox(1, b), ObjectBox(39, a), ObjectBox(39, b)]
    preds = [ObjectPrediction(ObjectBox(39, a), .9), ObjectPrediction(ObjectBox(1, b), .9),
             ObjectPrediction(ObjectBox(39, b), .3)]
    evaluator, regular = ObjectEvaluator(), ObjectEvaluator()
    assert evaluator.update_with_support(refs, preds) == (
        "ambiguous", "forced", "ambiguous", "impossible"
    )
    assert regular.update(refs, preds) is None
    assert evaluator.summary() == regular.summary()
    assert evaluator.update_with_support(refs, []) == ("impossible",) * 4
    regular.update(refs, [])
    assert evaluator.summary() == regular.summary()


def test_equal_multiset_and_no_reference():
    a, b = ObjectBox(39, Box(.1, .1, .2, .2)), ObjectBox(39, Box(.7, .7, .8, .8))
    evaluator = ObjectEvaluator()
    refs = [a, b, a]
    preds = [ObjectPrediction(o, .9) for o in (b, a, a)]
    assert evaluator.update_with_support(refs, preds) == ("forced",) * 3
    assert evaluator.update_with_support([], preds) == ()
    before = evaluator.summary()
    with pytest.raises(ValueError):
        evaluator.update_with_support([ObjectBox(80, a.box)], preds)
    assert evaluator.summary() == before
