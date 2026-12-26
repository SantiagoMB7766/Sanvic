"""Pixel-grid supervision checks against literal sets of occupied cells."""

from dataclasses import replace
from itertools import combinations, product
import math

import pytest

from sanvic.object_evaluation import Box, ObjectBox
from tools.bottle_pixels import PixelCheck, supervise_pixels
from tools.bottle_supervision import TrainingFrame, supervise


FULL = Box(0, 0, 1, 1)
HALF = Box(0, 0, 0.5, 1)
BASE = TrainingFrame(0, 0, "train", "exhaustive", (ObjectBox(39, FULL),), (), (HALF,))


def test_ties_on_only_one_unexcluded_intersection():
    second = ObjectBox(39, Box(0, 0, 0.25, 0.25))
    both = replace(BASE, view=1, bottles=BASE.bottles + (second,))
    partial = replace(BASE, view=2, coverage="partial", ignored=(second.box,))
    touching = replace(partial, view=3, ignored=(Box(0.5, 0, 1, 1),))
    empty = replace(BASE, view=4, proposals=())
    frames = (BASE, both, partial, touching, empty)
    result = supervise_pixels(frames, ((4, 8),) * len(frames))
    assert result == PixelCheck(((0,), (), (), (0,), ()), ((),) * 5, supervise(frames))
    assert [row[0].kind for row in result.targets[:-1]] == [
        "positive", "ambiguous", "excluded", "positive",
    ]


def test_single_conflict_withholds_global_weights_and_keeps_repeated_indices():
    ref = Box(1 / 3, 0, 1, 1)
    cut = Box(1 / 3, 0, 2 / 3, 1)
    bad = replace(BASE, view=3, family=89, bottles=(ObjectBox(39, ref),),
                  proposals=(cut, ref, cut, Box(0, 0, 1 / 3, 1)))
    assert supervise((bad,))[0][0].kind == "ambiguous"
    result = supervise_pixels((BASE, bad), ((4, 8), (1, 3)))
    assert result == PixelCheck(((0,), (0, 2)), ((), (0, 2)), None)
    assert supervise_pixels((bad, BASE), ((1, 3), (4, 8))).conflicts == ((0, 2), ())


def test_genuine_miss_can_round_up_without_an_exact_tie():
    # One square pixel short of half of the 2n by n reference.
    n = 2**27
    box = Box(0, 0, (n + 1) / (2 * n), (n - 1) / n)
    frame = replace(BASE, proposals=(box,))
    assert supervise((frame,))[0][0].kind == "positive"
    assert supervise_pixels((frame,), ((n, 2 * n),)) == PixelCheck(((),), ((0,),), None)


def test_round_trip_accepts_division_even_if_product_is_not_exact():
    assert 29 / 100 * 100 != 29
    frame = replace(BASE, proposals=(Box(29 / 100, 0, 1, 1),))
    assert supervise_pixels((frame,), ((1, 100),)).targets == supervise((frame,))
    limit = 2**31 - 1
    last = replace(BASE, proposals=(Box((limit - 1) / limit, 0, 1, 1),))
    assert supervise_pixels((last,), ((limit, limit),)).targets == supervise((last,))


def test_exact_half_with_direct_normalized_area_discrepancy():
    a = Box(4 / 720, 28 / 960, 18 / 720, 92 / 960)
    b = replace(a, x2=11 / 720)
    frame = replace(BASE, bottles=(ObjectBox(39, a),), proposals=(b,))
    area = (a.x2 - a.x1) * (a.y2 - a.y1)
    hit = (b.x2 - b.x1) * (b.y2 - b.y1)
    assert hit / (area + hit - hit) < 0.5
    # The published supervisor agrees with the pixels in this case.
    assert supervise_pixels((frame,), ((960, 720),)) == PixelCheck(
        ((0,),), ((),), supervise((frame,)),
    )


@pytest.mark.parametrize("shape", [(3, 5), (4, 4), (5, 3)])
def test_every_rectangle_pair_on_small_grids(shape):
    h, w = shape
    cells = {
        Box(x / w, y / h, u / w, v / h): set(product(range(x, u), range(y, v)))
        for x, u in combinations(range(w + 1), 2)
        for y, v in combinations(range(h + 1), 2)
    }
    inputs = tuple(
        replace(BASE, view=i, coverage="partial" if i % 2 else "exhaustive",
                bottles=(ObjectBox(39, box),), proposals=tuple(cells))
        for i, box in enumerate(cells)
    )
    targets = supervise(inputs)
    expected_ties, expected_conflicts = [], []
    for frame, rows in zip(inputs, targets, strict=True):
        ref = cells[frame.bottles[0].box]
        ties, conflicts = [], []
        for i, (other, row) in enumerate(zip(cells.values(), rows, strict=True)):
            hit, union = len(ref & other), len(ref | other)
            if 2 * hit == union:
                ties.append(i)
            if hit:
                kind = "positive" if 2 * hit >= union else "ambiguous"
            else:
                kind = "negative" if frame.coverage == "exhaustive" else "unreviewed"
            if row.kind != kind:
                conflicts.append(i)
        expected_ties.append(tuple(ties))
        expected_conflicts.append(tuple(conflicts))
    result = supervise_pixels(inputs, (shape,) * len(inputs))
    assert result.ties == tuple(expected_ties)
    assert result.conflicts == tuple(expected_conflicts)
    assert result.targets == (None if any(expected_conflicts) else targets)


@pytest.mark.parametrize("size", [
    (), None, (1,), (1, 2, 3), [1, 2], (0, 1), (2, -1), (2**31, 1), (1, 2**31),
    (1.0, 1), (1, False), (2, True), (2, 10**400),
])
def test_invalid_size(size):
    with pytest.raises(ValueError):
        supervise_pixels((BASE,), (size,))


@pytest.mark.parametrize("frames,sizes", [
    ((), ()), ([BASE], ((2, 2),)), ((BASE,), [(2, 2)]), ((BASE,), None),
    ((BASE,), ()), ((BASE,), ((2, 2), (2, 2))),
    ((BASE, BASE), ((2, 2), (2, 2))), ((BASE,) * 4097, ((2, 2),) * 4097),
])
def test_unbound_or_repeated_views(frames, sizes):
    with pytest.raises(ValueError):
        supervise_pixels(frames, sizes)


@pytest.mark.parametrize("edge", [math.nextafter(0.5, 1), math.nextafter(0.5, 0), 0.1])
def test_no_snapping_even_for_ignored_or_unused_coordinates(edge):
    box = Box(0, 0, edge, 1)
    for frame in (
        replace(BASE, bottles=(ObjectBox(39, box),), proposals=()),
        replace(BASE, coverage="partial", ignored=(box,), proposals=()),
        replace(BASE, coverage="partial", ignored=(FULL,), proposals=(box,)),
    ):
        with pytest.raises(ValueError, match="integer pixels"):
            supervise_pixels((frame,), ((2, 2),))


def test_supervision_contract_before_pixel_scan():
    for frame in (
        replace(BASE, partition="validation"), replace(BASE, partition="test"),
        replace(BASE, coverage="absent"), replace(BASE, proposals=(HALF,) * 8401),
        replace(BASE, bottles=BASE.bottles * 2), replace(BASE, ignored=(HALF,)),
    ):
        with pytest.raises(ValueError):
            supervise_pixels((frame,), ((2, 2),))
    missing = replace(BASE, bottles=(), coverage="absent", proposals=(HALF,) * 8400)
    assert supervise_pixels((missing,), ((2, 2),)).targets == supervise((missing,))
    many = tuple(replace(missing, view=i) for i in range(32))
    with pytest.raises(ValueError, match="budget"):
        supervise_pixels(many, ((2, 2),) * len(many))
