"""Bounded square crops for an offline proposal experiment, without image access.

The grid depends only on dimensions and a call budget. No model is run here.
Local coordinates must already refer to the unpadded, unscaled square crop.
"""

from dataclasses import dataclass, field
import math
import sys

import numpy as np

from sanvic.detection import COCO_LABELS, Detection, _nms


_MAX_TILES = 128
_MAX_ROWS = 50


def _size(pair: tuple[int, int]) -> None:
    if (type(pair) is not tuple or len(pair) != 2
            or any(type(v) is not int or not 1 <= v <= 8192 for v in pair)):
        raise ValueError("Expected (height, width) in pixels, each in 1..8192")


def _count(length: int, extent: int, side: int) -> int:
    if side == length:
        return 1
    step = side - extent
    if step <= 0:
        return _MAX_TILES + 1
    return 1 + (length - side + step - 1) // step


def _starts(length: int, side: int, count: int) -> tuple[int, ...]:
    # Spread the remainder across all gaps instead of concentrating overlap
    # at the far border. No step exceeds side - extent.
    if count == 1:
        return (0,)
    return tuple(i * (length - side) // (count - 1) for i in range(count))


@dataclass(frozen=True, slots=True)
class Tile:
    """Top left in the original frame and side in pixels. Right/bottom excluded."""

    x: int
    y: int
    side: int


@dataclass(frozen=True, slots=True)
class TilePlan:
    """Smallest feasible side for a rectangular grid of square crops.

    ``object_size`` bounds the height and width of a continuous box that must
    fit completely in at least one crop, wherever it lies inside the frame.
    ``max_tiles`` counts crops, exclusive of any full-frame evaluation.
    """

    frame_size: tuple[int, int]
    object_size: tuple[int, int]
    max_tiles: int
    tiles: tuple[Tile, ...] = field(init=False)
    _xs: tuple[int, ...] = field(init=False, repr=False)
    _ys: tuple[int, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        _size(self.frame_size)
        _size(self.object_size)
        if type(self.max_tiles) is not int or not 1 <= self.max_tiles <= _MAX_TILES:
            raise ValueError("Expected a tile budget in 1..128")
        height, width = self.frame_size
        h, w = self.object_size
        low, high = max(h, w), min(height, width)

        def fits(side: int) -> bool:
            return _count(height, h, side) * _count(width, w, side) <= self.max_tiles

        if low > high or not fits(high):
            raise ValueError("No square grid covers these extents within the budget")
        while low < high:
            mid = (low + high) // 2
            if fits(mid):
                high = mid
            else:
                low = mid + 1
        ys = _starts(height, low, _count(height, h, low))
        xs = _starts(width, low, _count(width, w, low))
        object.__setattr__(self, "_xs", xs)
        object.__setattr__(self, "_ys", ys)
        object.__setattr__(self, "tiles", tuple(Tile(x, y, low) for y in ys for x in xs))

    def _owns(self, index: int, box: tuple[float, float, float, float]) -> bool:
        row, col = divmod(index, len(self._xs))
        side = self.tiles[index].side

        def inside(starts: tuple[int, ...], i: int, a: float, b: float) -> bool:
            # Compare twice the local center with the bisectors of neighboring
            # crop centers. Sum before rounding to global pixel coordinates.
            origin = starts[i]
            if i and math.fsum((a, b, origin - starts[i - 1] - side)) < 0:
                return False
            return (i + 1 == len(starts)
                    or math.fsum((a, b, origin - starts[i + 1] - side)) < 0)

        x1, y1, x2, y2 = box
        return inside(self._xs, col, x1, x2) and inside(self._ys, row, y1, y2)


def _number(value: float, maximum: int) -> bool:
    return type(value) in (float, int) and 0 <= value <= maximum


def _translate(tile: Tile, item: Detection) -> Detection:
    if (type(item) is not Detection or type(item.class_id) is not int
            or not 0 <= item.class_id < len(COCO_LABELS)
            or type(item.label) is not str or item.label != COCO_LABELS[item.class_id]
            or not _number(item.score, 1)
            or type(item.box_xyxy) is not tuple or len(item.box_xyxy) != 4
            or not all(_number(v, tile.side) for v in item.box_xyxy)):
        raise ValueError("Invalid local COCO detection")
    a, b, c, d = item.box_xyxy
    x1, x2 = tile.x + float(a), tile.x + float(c)
    y1, y2 = tile.y + float(b), tile.y + float(d)
    # Translation can collapse a tiny local interval in binary64. NMS also
    # needs a nonzero, normal area to form the overlap ratio.
    if x1 >= x2 or y1 >= y2 or (x2 - x1) * (y2 - y1) < sys.float_info.min:
        raise ValueError("Degenerate translated detection")
    return Detection(item.class_id, item.label, float(item.score), (x1, y1, x2, y2))


def fuse_tiles(
    plan: TilePlan, outputs: tuple[tuple[Tile, tuple[Detection, ...]], ...], *,
    center_only: bool, nms_iou: float, limit: int,
) -> tuple[Detection, ...]:
    """Map all crop outputs to frame pixels and apply global class-aware NMS.

    Pass one pair per planned tile in row-major order, even for empty outputs.
    Equal scores retain tile order then detector order. ``center_only`` keeps
    the nearest tile to each proposed center, ties to the right/bottom.
    """
    if (type(plan) is not TilePlan or type(outputs) is not tuple
            or len(outputs) != len(plan.tiles) or type(center_only) is not bool
            or not _number(nms_iou, 1) or nms_iou == 0
            or type(limit) is not int or not 1 <= limit <= _MAX_ROWS):
        raise ValueError("Invalid grid, output count or fusion settings")
    rows = []
    for index, pair in enumerate(outputs):
        if type(pair) is not tuple or len(pair) != 2:
            raise ValueError("Expected a tile and its detections")
        tile, detections = pair
        if (type(tile) is not Tile or any(type(v) is not int for v in (tile.x, tile.y, tile.side))
                or tile != plan.tiles[index] or type(detections) is not tuple
                or len(detections) > _MAX_ROWS):
            raise ValueError("Unexpected tile, order or detection count")
        for item in detections:
            mapped = _translate(tile, item)
            if not center_only or plan._owns(index, item.box_xyxy):
                rows.append(mapped)
    if not rows:
        return ()
    rows.sort(key=lambda r: -r.score)
    boxes = np.asarray([r.box_xyxy for r in rows], dtype=np.float64)
    classes = np.asarray([r.class_id for r in rows])
    return tuple(rows[i] for i in _nms(boxes, classes, limit, nms_iou))
