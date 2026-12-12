"""Generated assignment graphs only. No private proposals or held-out files."""

from dataclasses import replace
from itertools import product
import random

import pytest

from sanvic.object_evaluation import Box
from sanvic.offline_spatial_budget import spatial_curve
from sanvic.offline_spatial_contrast import (
    DevelopmentImage, RankedImage, _common_range, compare_development,
)


A = Box(0, 0, .5, 1)
B = Box(.5, 0, 1, 1)
BOTH = Box(0, 0, 1, 1)
IMG = DevelopmentImage('a', 'g1', 'reviewed', (A, B))
OUT = RankedImage('a', ((A,), (B,)))


def maximum_sets(edges):
    # Independent exhaustive enumeration: one distinct target per proposal.
    possible = set()
    for assignment in product(*[[-1]+row for row in edges]):
        ids = [t for t in assignment if t != -1]
        if len(set(ids)) == len(ids):
            possible.add(frozenset(ids))
    n = max(map(len, possible))
    return n, [s for s in possible if len(s) == n]


def check_graph(left, right):
    a, sa = maximum_sets(left)
    b, sb = maximum_sets(right)
    shared = [len(u & v) for u, v in product(sa, sb)]
    assert _common_range(left, right, a, b) == (min(shared), max(shared))


def test_exhaustive_two_by_three_paired_graphs():
    graphs = [[[j for j in range(3) if v & (1 << j)] for v in rows]
              for rows in product(range(8), repeat=2)]
    for left, right in product(graphs, repeat=2):
        check_graph(left, right)


def test_random_three_proposal_assignments():
    rng = random.Random(51)
    for _ in range(500):
        n = rng.randint(1, 7)
        left, right = ([[t for t in range(n) if rng.randrange(2)] for _ in range(3)]
                       for _ in range(2))
        check_graph(left, right)


def compare(images=(IMG,), rows=(OUT,), **kw):
    return compare_development(iter(images), iter(rows), **(
        dict(profiles=('base', 'new'), budget=3, min_iou=.5) | kw))


@pytest.mark.parametrize('left,right,expected', [
    ((A,), (B,), (1, 1)), ((A,), (A,), (0, 0)), ((BOTH,), (A,), (0, 1)),
    ((BOTH,), (BOTH,), (0, 1)),
])
def test_same_recall_different_identifiability(left, right, expected):
    c = compare(rows=[RankedImage('a', (left, right))]).total['new']
    assert c.gains == c.losses == expected
    assert c.recall_delta == 0


def test_rejected_provisional_missing_partial_and_exhaustive_negatives():
    images = [IMG, replace(IMG, key='b', status='provisional'),
              replace(IMG, key='c', status='rejected'), replace(IMG, key='d'),
              DevelopmentImage('e', 'g2', 'reviewed', (), True)]
    rows = [RankedImage('a', ((A, A), None)), replace(OUT, key='b'),
            replace(OUT, key='c'), RankedImage('e', ((), (B,)))]
    report = compare(images, rows)
    c = report.total['new']
    assert (report.provisional, report.rejected, c.images) == (1, 1, 3)
    assert (c.targets, c.baseline_hits, c.candidate_hits) == (4, 1, 0)
    assert (c.baseline_omitted, c.candidate_omitted) == (1, 2)
    assert (c.baseline_offered, c.candidate_offered) == (2, 1)
    assert c.baseline_unadjudicated == 1 and c.candidate_unadjudicated == 0
    assert c.paired_exhaustive_images == 1
    assert c.baseline_fp_paired == 0 and c.candidate_fp_paired == 1
    assert report.groups['g2']['new'].recall_delta is None
    assert report.groups['g1']['new'].losses == (1, 1)


def test_five_frozen_profiles_match_separate_evaluations():
    rng = random.Random(14)
    profiles = tuple('abcde')
    images, outputs = [], []
    for i in range(100):
        key = f'{i:03}'
        images.append(DevelopmentImage(key, str(i % 7), 'reviewed', (A, B)))
        outputs.append(RankedImage(key, tuple(tuple(rng.choices([A, B, BOTH], k=rng.randrange(4)))
                                               for _ in profiles)))
    for k, t in product((1, 3), (.5, .75)):
        c = compare(images, outputs, profiles=profiles, min_iou=t, budget=k)
        for i, name in enumerate(profiles[1:], 1):
            combined = c.total[name]
            expected = sum(spatial_curve(row.targets, pred.ranked[i], budgets=(k,), min_iou=t)[0].matched
                           for row, pred in zip(images, outputs, strict=True))
            assert expected == combined.candidate_hits
            assert expected == sum(group[name].candidate_hits for group in c.groups.values())
            assert combined.gains[0]-combined.losses[0] == expected-combined.baseline_hits


@pytest.mark.parametrize('bad', [
    dict(images=[]), dict(images=[IMG, IMG]), dict(rows=[OUT, OUT]),
    dict(rows=[replace(OUT, key='0')]), dict(rows=[replace(OUT, ranked=((A,),))]),
    dict(images=[replace(IMG, status='test')]), dict(images=[replace(IMG, targets=())]),
    dict(images=[replace(IMG, group='')]), dict(images=[replace(IMG, exhaustive=1)]),
    dict(profiles=('a', 'a')), dict(profiles=('a',)), dict(budget=4), dict(budget=True),
    dict(min_iou=float('nan')), dict(min_iou=0), dict(rows=[None]),
])
def test_refuse_bad_pairing_or_profile(bad):
    with pytest.raises(ValueError):
        compare(**bad)


def test_leave_one_group_out_keeps_undefined_and_weighted_support():
    images = [replace(IMG, targets=(A,)), replace(IMG, key='b', group='g2')]
    rows = [RankedImage('a', ((), (A,))), RankedImage('b', ((A, B), (B,)))]
    report = compare(images, rows)
    assert report.total['new'].recall_delta == 0
    assert report.leave_one_group_out('new') == {'g1': -.5, 'g2': 1.}
    assert compare().leave_one_group_out('new') == {'g1': None}


def test_no_reviewed_support_is_not_perfect_recall():
    result = compare([replace(IMG, status='provisional')])
    assert result.provisional == 1 and not result.groups
    assert result.total['new'].recall_delta is None
