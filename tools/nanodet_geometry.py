"""Offline upper bound on the boxes the fixed NanoDet decoder can represent.

One frame, one normalized reference per object. Scores, top-k, NMS and the
output cap are deliberately absent. No pixels, predictions or weights.
"""

from dataclasses import dataclass

from sanvic.evaluation import _maximum_matching
from sanvic.nanodet import INPUT_SIZE, STRIDES
from sanvic.object_evaluation import Box


@dataclass(frozen=True, slots=True)
class GeometryBound:
    """Counts of references. Stride counts overlap, in NanoDet level order."""

    references: int
    reachable: int
    single_cell: int
    at_threshold: int
    perfect: int
    by_stride: tuple[int, ...]
    distinct_cells: int


def _extent(height: int, width: int) -> tuple[int, int]:
    # Same integer transform as prepare_input, including its one-pixel floor.
    longest = max(height, width)
    return max(1, height * INPUT_SIZE // longest), max(1, width * INPUT_SIZE // longest)


def _intervals(
    start: float, end: float, extent: int, stride: int, quarters: int,
) -> tuple[int, list[tuple[int, int, int]]]:
    """Return reference length and (cell, intersection, proposal length).

    Work in integer units of 1/(2*denominator) canvas pixels. Box's int
    and float coordinates have power-of-two denominators, even subnormals.
    """
    a, da = start.as_integer_ratio()
    b, db = end.as_integer_ratio()
    denominator = max(da, db)
    lo = a * (denominator // da) * (2 * extent)
    hi = b * (denominator // db) * (2 * extent)
    span = hi - lo
    pad = (INPUT_SIZE - extent) // 2

    def clipped(twice_position: int) -> int:
        return min(2 * extent, max(0, twice_position)) * denominator

    intervals = []
    for cell in range(INPUT_SIZE // stride):
        center = 2 * cell * stride + stride - 1 - 2 * pad
        # Clip each possible endpoint independently. Centers in the padding
        # can still generate valid boxes intersecting the resized content.
        leftmost = clipped(center - 14 * stride)
        rightmost = clipped(center + 14 * stride)
        if leftmost >= hi or rightmost <= lo:
            continue
        pivot = clipped(center)
        # Each side can move independently. Moving toward the reference
        # removes excess or increases overlap, never lowering IoU.
        left = min(pivot, max(leftmost, lo))
        right = max(pivot, min(rightmost, hi))
        overlap = min(hi, right) - max(lo, left)
        length = right - left
        # 2-D IoU cannot exceed either 1-D IoU: the union contains
        # the union of these intervals over the transverse overlap.
        if 4 * overlap >= quarters * (span + length - overlap):
            intervals.append((cell, overlap, length))
    return span, intervals


def _cells(
    box: Box, height: int, width: int, stride: int, quarters: int,
) -> tuple[list[int], bool, bool]:
    """Level-local indices and whether any IoU exceeds the gate or equals 1."""
    w, xs = _intervals(box.x1, box.x2, width, stride, quarters)
    h, ys = _intervals(box.y1, box.y2, height, stride, quarters)
    area = w * h
    side = INPUT_SIZE // stride
    cells = []
    above = perfect = False
    for y, iy, py in ys:
        for x, ix, px in xs:
            intersection = ix * iy
            union = area + px * py - intersection
            if 4 * intersection >= quarters * union:
                cells.append(y * side + x)
                above |= 4 * intersection > quarters * union
                perfect |= intersection == union
    return cells, above, perfect


def geometry_bound(
    frame_size: tuple[int, int], references: list[Box] | tuple[Box, ...],
    *, min_iou: float = 0.5,
) -> GeometryBound:
    """Optimistic full-frame geometry at IoU 0.5 or 0.75, inclusive.

    Pass (height, width) before NanoDet's resize and up to 500 normalized
    xyxy boxes in that same frame. Use only authorized, reviewed inputs.
    Empty input means zero supplied boxes; it makes no absence claim.
    `distinct_cells` enforces at most one result per anchor across all
    supplied references. `at_threshold` counts exact best-IoU ties in
    the ideal closed intervals for the supplied numeric coordinates.
    """
    if (
        type(frame_size) is not tuple or len(frame_size) != 2
        or any(type(v) is not int or not 1 <= v < 2**31 for v in frame_size)
    ):
        raise ValueError("Expected (height, width) as positive integers below 2**31")
    if type(min_iou) is not float or min_iou not in (0.5, 0.75):
        raise ValueError("Expected geometric IoU 0.5 or 0.75")
    if type(references) not in (tuple, list) or len(references) > 500:
        raise ValueError("Expected at most 500 reference boxes")
    boxes = tuple(references)
    if any(type(box) is not Box for box in boxes):
        raise ValueError("Expected normalized Box objects")

    rh, rw = _extent(*frame_size)
    quarters = int(min_iou * 4)
    levels = [0] * len(STRIDES)
    edges: list[list[int]] = []
    ties = exact = 0
    for box in boxes:
        row = []
        offset = 0
        above = perfect = False
        for level, stride in enumerate(STRIDES):
            cells, higher, same = _cells(box, rh, rw, stride, quarters)
            levels[level] += bool(cells)
            row.extend(offset + cell for cell in cells)
            offset += (INPUT_SIZE // stride) ** 2
            above |= higher
            perfect |= same
        edges.append(row)
        ties += bool(row) and not above
        exact += perfect
    return GeometryBound(
        references=len(edges),
        reachable=sum(bool(row) for row in edges),
        single_cell=sum(len(row) == 1 for row in edges),
        at_threshold=ties,
        perfect=exact,
        by_stride=tuple(levels),
        distinct_cells=len(_maximum_matching(edges)),
    )
