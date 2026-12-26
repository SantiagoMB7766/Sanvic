"""Grid coverage and fusion of artificial proposals. No models or pictures."""

from dataclasses import replace
from functools import lru_cache
import itertools
import math
import random

import pytest

from sanvic.detection import COCO_LABELS, Detection
from tools.detection_tiles import Tile, TilePlan, fuse_tiles


def _bottle(box, score=0.8):
    return Detection(39, "bottle", score, box)


def _fuse(plan, rows, *, centers=True, gate=0.5, limit=50):
    return fuse_tiles(plan, rows, center_only=centers, nms_iou=gate, limit=limit)


@lru_cache(maxsize=None)
def _by_subsets(length, extent, side):
    # Test every possible origin of a box, including half-pixel positions.
    # Containment changes only at integers for an integer box length.
    for count in range(1, length + 1):
        for starts in itertools.combinations(range(length - side + 1), count):
            if all(any(2 * a <= i and i + 2 * extent <= 2 * (a + side) for a in starts)
                   for i in range(2 * (length - extent) + 1)):
                return count
    return math.inf


def test_smallest_side_against_exhaustive_grid_search():
    for h, w in itertools.product(range(1, 8), repeat=2):
        for a, b in itertools.product(range(1, h + 1), range(1, w + 1)):
            candidates = [
                (s, _by_subsets(h, a, s) * _by_subsets(w, b, s))
                for s in range(max(a, b), min(h, w) + 1)
            ]
            for budget in (1, 2, 4, 9, 64):
                choices = [pair for pair in candidates if pair[1] <= budget]
                if not choices:
                    with pytest.raises(ValueError):
                        TilePlan((h, w), (a, b), budget)
                    continue
                plan = TilePlan((h, w), (a, b), budget)
                assert (plan.tiles[0].side, len(plan.tiles)) == min(choices)


@pytest.mark.parametrize("size,extent,budget,side,count", [
    ((1, 1), (1, 1), 1, 1, 1),
    ((8192, 8192), (8192, 8192), 128, 8192, 1),
    ((3840, 2160), (192, 64), 6, 1408, 6),
    ((2160, 3840), (64, 192), 6, 1408, 6),
    ((4032, 3024), (192, 64), 128, 434, 128),
    ((8, 13), (2, 2), 9, 5, 8),
    ((8, 12), (8, 2), 2, 8, 2),
])
def test_grid_boundaries(size, extent, budget, side, count):
    plan = TilePlan(size, extent, budget)
    h, w = size
    a, b = extent
    assert len(set(plan.tiles)) == len(plan.tiles) == count
    assert plan.tiles[0] == Tile(0, 0, side)
    assert plan.tiles[-1] == Tile(w - side, h - side, side)
    assert all(t.side == side for t in plan.tiles)
    assert tuple(sorted(plan.tiles, key=lambda t: (t.y, t.x))) == plan.tiles
    for values, axis in (({t.x for t in plan.tiles}, b), ({t.y for t in plan.tiles}, a)):
        gaps = [y - x for x, y in itertools.pairwise(sorted(values))]
        assert not gaps or (max(gaps) <= side - axis and max(gaps) - min(gaps) <= 1)


@pytest.mark.parametrize("size", [
    None, [], [2, 2], (1,), (1, 2, 3), (2.0, 2), (True, 1), (2, False),
    (0, 1), (1, -1), (8193, 1), (1, 8193), ("1", 1),
])
def test_invalid_dimensions(size):
    with pytest.raises(ValueError):
        TilePlan(size, (1, 1), 1)
    with pytest.raises(ValueError):
        TilePlan((2, 2), size, 1)


@pytest.mark.parametrize("budget", [0, -1, 129, True, 2.0, None])
def test_invalid_budget(budget):
    with pytest.raises(ValueError):
        TilePlan((2, 2), (1, 1), budget)


@pytest.mark.parametrize("shape,extent,budget", [
    ((1, 2), (1, 1), 2), ((5, 5), (1, 6), 1), ((8192, 2), (1, 1), 128),
    ((8, 12), (1, 8), 128), ((3840, 2160), (640, 216), 2),
])
def test_no_feasible_grid(shape, extent, budget):
    with pytest.raises(ValueError, match="No square grid"):
        TilePlan(shape, extent, budget)


def test_owner_contains_box_even_along_the_outer_edges():
    plan = TilePlan((17, 19), (3, 2), 16)
    for left, top in itertools.product(range(35), range(29)):
        x, y = left / 2, top / 2
        expected = _bottle((x, y, x + 2, y + 3))
        outputs = []
        owners = []
        for tile in plan.tiles:
            i, j = x - tile.x, y - tile.y
            row = ()
            if 0 <= i <= tile.side - 2 and 0 <= j <= tile.side - 3:
                row = (_bottle((i, j, i + 2, j + 3)),)
            outputs.append((tile, row))
            owners.append(((i + 1 - tile.side/2)**2 + (j + 1.5 - tile.side/2)**2, -len(owners)))
        # NMS threshold 1 leaves even identical copies intact.
        assert _fuse(plan, tuple(outputs), gate=1) == (expected,)
        index = -min(owners)[1]
        assert outputs[index][1]
        isolated = tuple((tile, row if i == index else ()) for i, (tile, row) in enumerate(outputs))
        assert _fuse(plan, isolated, gate=1) == (expected,)


def test_center_exactly_on_seam_and_rounded_sum():
    plan = TilePlan((8, 12), (2, 2), 2)
    a, b = plan.tiles
    right = (b, (_bottle((1, 1, 3, 2), 0.6),))
    left = (a, (_bottle((5, 1, 7, 2)),))
    assert _fuse(plan, (left, right)) == (_bottle((5, 1, 7, 2), 0.6),)
    assert _fuse(plan, (left, right), centers=False) == left[1]
    below = _bottle((math.nextafter(5.0, 0), 1, 7, 2))
    assert below.box_xyxy[0] + 7 == 12
    assert _fuse(plan, ((a, (below,)), (b, ()))) == (below,)
    assert not _fuse(plan, (left, (b, ())))


def test_fusion_is_class_aware_stable_and_has_strict_iou_cutoff():
    plan = TilePlan((8, 12), (2, 2), 2)
    a, b = plan.tiles
    big = _bottle((4, 0, 8, 8))
    half = _bottle((0, 0, 2, 8))
    other = Detection(75, COCO_LABELS[75], 0.9, (0, 0, 4, 8))
    top = replace(other, box_xyxy=big.box_xyxy)
    rows = ((a, (big, big)), (b, (half, other)))
    assert _fuse(plan, rows, centers=False) == (top, big, _bottle((4, 0, 6, 8)))
    assert _fuse(plan, rows, centers=False, gate=math.nextafter(0.5, 0)) == (top, big)
    assert _fuse(plan, rows, centers=False, limit=1) == (top,)
    assert _fuse(plan, ((a, ()), (b, ()))) == ()


def test_reject_lost_intervals_and_tiny_area():
    plan = TilePlan((8, 12), (2, 2), 2)
    a, b = plan.tiles
    tiny = math.nextafter(0.0, 1.0)
    for box in ((0, 1, tiny, 2), (0, 1, 1e-30, 2)):
        with pytest.raises(ValueError, match="Degenerate"):
            _fuse(plan, ((a, ()), (b, (_bottle(box),))))
    with pytest.raises(ValueError, match="Degenerate"):
        _fuse(plan, ((a, (_bottle((0, 0, tiny, 1)),)), (b, ())))


@pytest.mark.parametrize("invalid", [
    None, (), ((Tile(0, 0, 8), ()),), ((Tile(0, 0, 8), ()),) * 2,
    ((Tile(4, 0, 8), ()), (Tile(0, 0, 8), ())),
    ((Tile(0.0, 0, 8), ()), (Tile(4, 0, 8), ())),
    ((Tile(0, 0, 8), []), (Tile(4, 0, 8), ())),
    ((Tile(0, 0, 8), (None,)), (Tile(4, 0, 8), ())),
    ((Tile(0, 0, 8), (_bottle((1, 1, 2, 2)),)*51), (Tile(4, 0, 8), ())),
    ((Tile(0, 0, 8), ()), None),
])
def test_missing_repeated_disordered_or_unbounded_output(invalid):
    with pytest.raises(ValueError):
        _fuse(TilePlan((8, 12), (2, 2), 2), invalid)


@pytest.mark.parametrize("args", [
    {"centers": 1}, {"gate": 0}, {"gate": 1.001}, {"gate": True}, {"gate": math.nan},
    {"limit": False}, {"limit": 1.0}, {"limit": 51}, {"limit": 0},
])
def test_invalid_fusion_settings(args):
    plan = TilePlan((8, 8), (1, 1), 1)
    with pytest.raises(ValueError):
        _fuse(plan, ((plan.tiles[0], ()),), **args)


@pytest.mark.parametrize("changes", [
    {"score": math.inf}, {"score": math.nan}, {"score": True}, {"score": -1e-10},
    {"score": 1.1}, {"score": "0.5"}, {"label": "cup"}, {"class_id": -1},
    {"class_id": 80}, {"class_id": True}, {"class_id": 39.0}, {"box_xyxy": [1, 2, 3, 4]},
    {"box_xyxy": (1, 2)}, {"box_xyxy": (0, True, 1, 2)}, {"box_xyxy": (0, 0, 2, 8.1)},
    {"box_xyxy": (-1, 0, 2, 3)}, {"box_xyxy": (0, 0, 1, math.nan)},
    {"box_xyxy": (0, 2, 3, 1)}, {"box_xyxy": (0, 1, 0, 3)},
])
def test_invalid_data_rejected_even_outside_owner(changes):
    plan = TilePlan((8, 12), (2, 2), 2)
    a, b = plan.tiles
    row = replace(_bottle((6, 1, 8, 2)), **changes)
    with pytest.raises(ValueError):
        _fuse(plan, ((a, (row,)), (b, ())))


def test_random_fusion_against_scalar_scan():
    rng = random.Random(2612)
    plan = TilePlan((23, 39), (5, 7), 12)
    for _ in range(40):
        outputs = []
        for tile in plan.tiles:
            rows = []
            for _ in range(rng.randrange(9)):
                x, u = sorted(rng.sample(range(tile.side + 1), 2))
                y, v = sorted(rng.sample(range(tile.side + 1), 2))
                k = rng.choice((39, 39, 75))
                rows.append(Detection(k, COCO_LABELS[k], rng.choice((.4, .4, .9)), (x, y, u, v)))
            outputs.append((tile, tuple(rows)))
        for centers in (False, True):
            detections = []
            for tile, rows in outputs:
                for r in rows:
                    a, b, c, d = r.box_xyxy
                    x, y, u, v = a + tile.x, b + tile.y, c + tile.x, d + tile.y
                    best = min(
                        reversed(plan.tiles),
                        key=lambda t: (x+u-2*t.x-t.side)**2 + (y+v-2*t.y-t.side)**2,
                    )
                    if not centers or tile == best:
                        detections.append(replace(r, box_xyxy=(x, y, u, v)))
            expected = []
            for r in sorted(detections, key=lambda t: -t.score):
                x, y, u, v = r.box_xyxy
                for q in expected:
                    a, b, c, d = q.box_xyxy
                    overlap = max(0, min(u, c) - max(x, a)) * max(0, min(v, d) - max(y, b))
                    if r.class_id == q.class_id and 3*overlap > (u-x)*(v-y) + (c-a)*(d-b):
                        break
                else:
                    expected.append(r)
            assert _fuse(plan, tuple(outputs), centers=centers) == tuple(expected[:50])
