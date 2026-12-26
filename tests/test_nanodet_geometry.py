"""Verify the ideal decoder envelope without loading a network."""

import itertools
import math
import random

import numpy as np
import pytest

from sanvic import nanodet
from sanvic.detection import DetectionSettings
from sanvic.object_evaluation import Box
from tools.nanodet_geometry import GeometryBound, _cells, _extent, geometry_bound


@pytest.mark.parametrize("shape", [
    (1, 1), (416, 416), (1, 65535), (4097, 1), (133, 255), (317, 99),
    (3840, 2160), (4032, 3024),
])
def test_real_preprocessor_extent(shape):
    frame = np.zeros((*shape, 3), dtype=np.uint8)
    _, (top, left, h, w) = nanodet.prepare_input(frame)
    assert _extent(*shape) == (h, w)
    assert top == (416 - h) // 2 and left == (416 - w) // 2


@pytest.mark.parametrize("gate,right", [(0.5, 4.5), (0.75, 5.5)])
def test_inclusive_iou_and_adjacent_floats(gate, right):
    # Width 256, left padding 80. The closest usable center at x=3.5
    # needs 0.5 excess pixels to reach the left edge x=4.
    def report(edge):
        return geometry_bound((416, 256), [Box(4/256, 0, edge/256, 1/64)], min_iou=gate)

    assert report(right) == GeometryBound(1, 1, 1, 1, 0, (1, 0, 0), 1)
    assert report(math.nextafter(right, 0)).reachable == 0
    assert report(math.nextafter(right, math.inf)) == GeometryBound(1, 1, 1, 0, 0, (1, 0, 0), 1)


def test_competing_for_the_only_cell():
    boxes = [Box(4/256, 0, 4.5/256, 1/64), Box(4/256, 0, 4.6/256, 1/64)]
    expected = GeometryBound(2, 2, 2, 1, 0, (2, 0, 0), 1)
    assert geometry_bound((416, 256), boxes) == expected
    assert geometry_bound((416, 256), tuple(reversed(boxes))) == expected


def test_normalization_can_move_an_endpoint_past_an_anchor():
    # 300/2160 * 234 + 91 is exactly 123.5 in the raster. The float
    # ratio is slightly larger, so the center falls outside the box.
    left = 300 / 2160
    a, d = left.as_integer_ratio()
    assert 2 * a * 234 > 65 * d
    for x, exact in [(left, 0), (math.nextafter(left, 0), 1)]:
        box = Box(x, 1912/3840, 323/2160, 1976/3840)
        report = geometry_bound((3840, 2160), [box], min_iou=0.75)
        assert report.perfect == exact
        assert report.distinct_cells == report.single_cell == 1


def test_subnormal_reference_at_padded_corner():
    tiny = math.nextafter(0, 1)
    box = Box(0, 0, tiny, tiny)
    # The long axis is never padded. No center there can represent
    # the tiny interval at the upper edge even if the other axis can.
    assert geometry_bound((1, 2**31 - 1), [box]).reachable == 0
    # An anchor in the padding can realize a clipped side at exactly 0.
    assert geometry_bound((416, 256), [Box(0, 0, tiny, 1/64)]).perfect == 1


def test_maximum_frame_size_and_empty():
    assert geometry_bound((1, 1), ()) == GeometryBound(0, 0, 0, 0, 0, (0, 0, 0), 0)
    boxes = [Box(4/256, 0, 4.5/256, 1/64)] * 500
    assert geometry_bound((416, 256), boxes) == GeometryBound(500, 500, 500, 500, 0, (500, 0, 0), 1)
    with pytest.raises(ValueError):
        geometry_bound((416, 256), boxes + boxes[:1])


@pytest.mark.parametrize("size", [
    (0, 4), (5, -1), (True, 4), (4, 2**31), (5, 2.0), (4,), (1, 2, 3), [1, 2], None,
])
def test_invalid_size(size):
    with pytest.raises(ValueError):
        geometry_bound(size, [])


@pytest.mark.parametrize("gate", [1, False, "0.5", 0.0, 0.6, math.nan, math.inf])
def test_unsupported_gate(gate):
    with pytest.raises(ValueError):
        geometry_bound((5, 4), [], min_iou=gate)


@pytest.mark.parametrize("boxes", [None, {}, iter(()), [(0, 0, 1, 1)], [Box(0, 0, 1, 1), None]])
def test_invalid_references(boxes):
    with pytest.raises(ValueError):
        geometry_bound((5, 4), boxes)


def _vertex_intervals(center, radius, pad, length, start, end):
    # Prototype oracle, coordinates in 1/64 canvas pixels. Enumerate
    # breakpoints of both edges, including zero and maximal distance.
    low, high = start * length, end * length
    pivot = int((center - pad) * 64)
    left = max(0, pivot - radius * 64)
    right = min(length * 64, pivot + radius * 64)
    if right <= low or left >= high:
        return ()
    mid = max(0, min(pivot, length * 64))
    vertices = {low, high, left, right, mid}
    return {
        (b - a, min(high, b) - max(low, a))
        for a, b in itertools.product(vertices, repeat=2)
        if left <= a <= mid <= b <= right and min(high, b) > max(low, a)
    }


def _enumerate_cells(shape, coords):
    frame = np.zeros((*shape, 3), dtype=np.uint8)
    _, (top, left, h, w) = nanodet.prepare_input(frame)
    x, y, r, b = coords
    area = (r - x) * w * (b - y) * h
    anchors, strides = nanodet._anchors()
    result = {2: set(), 3: set(), 4: set()}
    for cell, ((cx, cy), stride) in enumerate(zip(anchors, strides, strict=True)):
        xs = _vertex_intervals(cx, int(7 * stride), left, w, x, r)
        if not xs:
            continue
        ys = _vertex_intervals(cy, int(7 * stride), top, h, y, b)
        for (pw, iw), (ph, ih) in itertools.product(xs, ys):
            inter = iw * ih
            union = area + pw * ph - inter
            for q in result:
                if 4 * inter >= q * union:
                    result[q].add(cell)
    return result


@pytest.mark.parametrize("shape", [(80, 31), (19, 51), (129, 128), (1, 501)])
def test_all_cells_against_vertex_enumeration_and_hall_deficit(shape):
    rng = random.Random(56331)
    boxes = []
    oracles = []
    h, w = _extent(*shape)
    for x, y, r, b in [(0, 0, 64, 64), (0, 0, 1, 1), (60, 2, 64, 64)] + [
        (i, j, rng.randint(i + 1, 64), rng.randint(j + 1, 64))
        for i, j in [(rng.randrange(64), rng.randrange(64)) for _ in range(3)]
    ]:
        box = Box(x/64, y/64, r/64, b/64)
        oracle = _enumerate_cells(shape, (x, y, r, b))
        for q in (2, 3):
            offset = 0
            candidates = set()
            perfect = False
            for step in (8, 16, 32):
                cells, _, full = _cells(box, h, w, step, q)
                perfect |= full
                candidates.update(offset + k for k in cells)
                offset += (416 // step)**2
            assert candidates == oracle[q]
            assert perfect == bool(oracle[4])
        boxes.append(box)
        oracles.append(oracle)
    for q in (2, 3):
        groups = [o[q] for o in oracles]
        deficit = max(
            len(subset) - len(set().union(*subset))
            for size in range(len(groups) + 1)
            for subset in itertools.combinations(groups, size)
        )
        report = geometry_bound(shape, boxes, min_iou=q/4)
        assert report.distinct_cells == len(groups) - deficit
        assert report.reachable == sum(bool(g) for g in groups)
        assert report.single_cell == sum(len(g) == 1 for g in groups)
        assert report.perfect == sum(bool(o[4]) for o in oracles)


@pytest.mark.parametrize("level", [0, 1, 2])
@pytest.mark.parametrize("cell", ["middle", "padding", "end"])
def test_synthetic_logits_have_their_original_cell(level, cell):
    h, w = 416, 256
    outputs = []
    for k, s in enumerate(nanodet.STRIDES):
        side = 416 // s
        classes = np.zeros((1, side**2, 80), dtype=np.float32)
        regression = np.zeros((1, side**2, 32), dtype=np.float32)
        if k == level:
            column = {"middle": side//2, "padding": 80//s - 1, "end": 335//s}[cell]
            index = (side//2) * side + column
            classes[0, index, 39] = 0.9
            distances = regression[0, index].reshape(4, 8)
            distances.fill(-1000)
            distances[[0, 1, 2, 3], [3, 7, 5, 1]] = 0
        outputs.extend((classes, regression))
    detection, = nanodet.decode_output(outputs, (h, w), (0, 80, h, w), DetectionSettings())
    x, y, r, b = detection.box_xyxy
    box = Box(x/w, y/h, r/w, b/h)
    cells, above, _ = _cells(box, h, w, nanodet.STRIDES[level], 3)
    assert above and index in cells
