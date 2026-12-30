"""Bounded offline geometric association of explicitly seeded bottles.

No inference, identity certificate, automatic re-seeding, pixels or runtime.
A candidate is a mutually unambiguous geometric link, not proof of identity.
"""

from dataclasses import dataclass

from .detection import Detection
from .temporal import MAX_NS, ObservationRef

Box = tuple[float, float, float, float]
MAX_SEEDS = 64
MAX_BOTTLES = 128
MAX_DETECTIONS = 1000


@dataclass(frozen=True, slots=True)
class BottleLink:
    seed: int
    detection_index: int | None
    box: Box | None
    reason: str


@dataclass(frozen=True, slots=True)
class BottleFrame:
    ref: ObservationRef
    links: tuple[BottleLink, ...]
    unused: tuple[int, ...]
    duplicates: tuple[int, ...]


def _number(value, lower, upper):
    return type(value) in (int, float) and lower <= value <= upper


def _iou(a, b):
    area = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return area / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1])-area)


def _duplicates(boxes, threshold):
    result = set()
    for i, a in enumerate(boxes):
        for j in range(i):
            if _iou(a, boxes[j]) >= threshold:
                result.update((i, j))
    return result


def _bottles(detections, grid):
    if type(detections) is not tuple or len(detections) > MAX_DETECTIONS:
        raise ValueError("Invalid detection batch")
    w, h = grid
    result = []
    for i, d in enumerate(detections):
        if type(d) is not Detection or type(d.class_id) is not int or type(d.label) is not str:
            raise ValueError("Invalid detection")
        if d.class_id != 39 and d.label != "bottle":
            continue
        box = d.box_xyxy
        if (d.class_id != 39 or d.label != "bottle" or not _number(d.score, 0, 1)
                or type(box) is not tuple or len(box) != 4
                or not all(_number(v, 0, cap) for v, cap in zip(box, (w, h, w, h)))
                or not (box[2]-box[0] >= 1 and box[3]-box[1] >= 1)):
            raise ValueError("Invalid bottle detection")
        if len(result) == MAX_BOTTLES:
            raise ValueError("Too many bottle detections")
        result.append((i, box))
    return result


class OfflineMultiBottle:
    """One camera/session, explicit seeds and terminal individual losses.

    All admissible edges are retained before any decision. Only an edge with
    degree one at BOTH ends and no duplicate conflict is a candidate.
    No greedy elimination, confidence tie-break or forced assignment.
    """

    def __init__(self, ref: ObservationRef, seeds: tuple[Detection, ...], *,
                 grid_size: tuple[int, int], max_shift_px: float,
                 duplicate_iou: float, max_gap_ns: int) -> None:
        if (type(ref) is not ObservationRef or type(grid_size) is not tuple
                or len(grid_size) != 2 or any(type(v) is not int or not 1 <= v <= 16384 for v in grid_size)
                or not _number(max_shift_px, 0, max(grid_size)) or max_shift_px == 0
                or not _number(duplicate_iou, 0, 1) or duplicate_iou == 0
                or type(max_gap_ns) is not int or not 1 <= max_gap_ns <= MAX_NS
                or type(seeds) is not tuple or not 1 <= len(seeds) <= MAX_SEEDS):
            raise ValueError("Invalid multibottle profile")
        boxes = tuple(box for _, box in _bottles(seeds, grid_size))
        if len(boxes) != len(seeds) or _duplicates(boxes, duplicate_iou):
            raise ValueError("Seeds must be distinct bottles")
        self._boxes: list[Box | None] = list(boxes)
        self._ref = ref
        self._grid = grid_size
        self._shift = max_shift_px
        self._dup = duplicate_iou
        self._gap = max_gap_ns
        self._closed = False

    def close(self) -> None:
        self._boxes[:] = [None] * len(self._boxes)
        self._closed = True

    def update(self, ref: ObservationRef, detections: tuple[Detection, ...], *,
               scene_valid: bool) -> BottleFrame:
        if self._closed:
            raise RuntimeError("New explicit initialization required")
        previous = self._ref
        try:
            if (type(ref) is not ObservationRef or type(scene_valid) is not bool
                    or ref.session_id != previous.session_id or ref.frame_index <= previous.frame_index
                    or ref.timestamp_ns < previous.timestamp_ns):
                raise ValueError("Invalid association observation")
            candidates = _bottles(detections, self._grid)
            boxes = tuple(box for _, box in candidates)
            duplicate = _duplicates(boxes, self._dup)
            gap = (ref.frame_index != previous.frame_index+1
                   or not 0 < ref.timestamp_ns-previous.timestamp_ns <= self._gap)
            edges = [tuple(j for j, b in enumerate(boxes)
                           if max(abs(x-y) for x, y in zip(a, b)) <= self._shift)
                     if a is not None and not gap and scene_valid else () for a in self._boxes]
            degree = [0] * len(boxes)
            for row in edges:
                for j in row:
                    degree[j] += 1
            links, used = [], set()
            for i, row in enumerate(edges):
                match = None
                if self._boxes[i] is None:
                    reason = "lost"
                elif gap or not scene_valid:
                    reason = "gap" if gap else "unknown_scene"
                elif not row:
                    reason = "no_candidate"
                elif len(row) != 1 or degree[row[0]] != 1:
                    reason = "ambiguous_assignment"
                elif row[0] in duplicate:
                    reason = "duplicate_detection"
                else:
                    match = row[0]
                    used.add(match)
                    reason = "visual_candidate"
                self._boxes[i] = boxes[match] if match is not None else None
                links.append(BottleLink(i, candidates[match][0] if match is not None else None,
                                        self._boxes[i], reason))
            self._ref = ref
            return BottleFrame(ref, tuple(links),
                               tuple(i for j, (i, _) in enumerate(candidates) if j not in used),
                               tuple(i for j, (i, _) in enumerate(candidates) if j in duplicate))
        except BaseException:
            self.close()
            raise
