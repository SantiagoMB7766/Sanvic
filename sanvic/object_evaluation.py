"""Bounded frame-by-frame object evaluation at a fixed score/IoU threshold.

This is maximum-cardinality matching, not COCO AP or score-greedy matching.
Images, identities and previous-frame annotations are never retained.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
import math
import sys

from .evaluation import _maximum_matching


_MIN_NORMAL = sys.float_info.min


def _unit_number(value: object) -> bool:
    """Accept only native numeric scalars in [0, 1], never bool.

    Compare before any float conversion: huge integers are out of range,
    and NaN/infinity fail the bounds without an overflow or type error.
    """
    return (type(value) is int or type(value) is float) and 0 <= value <= 1


@dataclass(frozen=True, slots=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        if not (
            all(_unit_number(v) for v in (self.x1, self.y1, self.x2, self.y2))
            and 0 <= self.x1 < self.x2 <= 1
            and 0 <= self.y1 < self.y2 <= 1
        ):
            raise ValueError("Expected finite positive-area normalized xyxy box")


def _area_parts(width: float, height: float) -> tuple[float, int]:
    """Represent an area as mantissa times a power of two, without underflow."""
    w, ew = math.frexp(width)
    h, eh = math.frexp(height)
    return w * h, ew + eh


def _small_intersection_iou(a: Box, b: Box, iw: float, ih: float) -> float:
    """Scale the union by its area exponent; round tiny ratios only at the end."""
    i, ei = _area_parts(iw, ih)
    aa, ea = _area_parts(a.x2 - a.x1, a.y2 - a.y1)
    ab, eb = _area_parts(b.x2 - b.x1, b.y2 - b.y1)
    exponent = max(ea, eb)
    union = (math.ldexp(aa, ea - exponent) + math.ldexp(ab, eb - exponent)
             - math.ldexp(i, ei - exponent))
    return math.ldexp(i / union, ei - exponent)


def box_iou(a: Box, b: Box) -> float:
    """Rescale each axis before area products, preserving IoU for tiny boxes."""
    iw = min(a.x2, b.x2) - max(a.x1, b.x1)
    if iw <= 0:
        return 0.0
    ih = min(a.y2, b.y2) - max(a.y1, b.y1)
    if ih <= 0:
        return 0.0
    # Disjoint/tangent boxes need no normalization or area arithmetic. Keep
    # the original scaled operations for positive overlap, including tiny boxes.
    sx = max(a.x2, b.x2) - min(a.x1, b.x1)
    sy = max(a.y2, b.y2) - min(a.y1, b.y1)
    intersection = (iw / sx) * (ih / sy)
    if intersection < _MIN_NORMAL:
        # Reuse the original overlap widths, not rounded normalized products.
        return _small_intersection_iou(a, b, iw, ih)
    area_a = ((a.x2 - a.x1) / sx) * ((a.y2 - a.y1) / sy)
    area_b = ((b.x2 - b.x1) / sx) * ((b.y2 - b.y1) / sy)
    return intersection / (area_a + area_b - intersection)


def _direct_box_adjacency(
    actual: Sequence[Box], detected: Sequence[Box], min_iou: float
) -> list[list[int]]:
    adjacency = []
    for box in actual:
        eligible = [
            (-score, j)
            for j, candidate in enumerate(detected)
            if (score := box_iou(box, candidate)) >= min_iou
        ]
        adjacency.append([j for _, j in sorted(eligible)])
    return adjacency


def _sparse_box_endpoints(
    actual: Sequence[Box], detected: Sequence[Box], axis: str, limit: int
) -> list[tuple[float, int, int, int]] | None:
    # End before start makes touching projections ineligible for positive IoU.
    endpoints = sorted(
        (getattr(box, edge), kind, side, index)
        for side, boxes in enumerate((actual, detected))
        for index, box in enumerate(boxes)
        for edge, kind in ((axis + "2", 0), (axis + "1", 1))
    )
    counts = [0, 0]
    overlaps = 0
    for _, kind, side, _ in endpoints:
        if kind:
            overlaps += counts[1 - side]
            if overlaps > limit:
                return None
            counts[side] += 1
        else:
            counts[side] -= 1
    return endpoints


def _box_adjacency(
    actual: Sequence[Box], detected: Sequence[Box], min_iou: float
) -> list[list[int]]:
    """Prune disjoint projections without changing IoU or adjacency ordering."""
    pairs = len(actual) * len(detected)
    if pairs < 4096:
        return _direct_box_adjacency(actual, detected, min_iou)
    endpoints = _sparse_box_endpoints(actual, detected, "x", pairs // 4)
    if endpoints is None:
        endpoints = _sparse_box_endpoints(actual, detected, "y", pairs // 4)
    if endpoints is None:
        return _direct_box_adjacency(actual, detected, min_iou)

    active: tuple[set[int], set[int]] = (set(), set())
    candidates: list[list[tuple[float, int]]] = [[] for _ in actual]
    for _, kind, side, index in endpoints:
        if not kind:
            active[side].remove(index)
            continue
        if side == 0:
            for j in active[1]:
                score = box_iou(actual[index], detected[j])
                if score >= min_iou:
                    candidates[index].append((-score, j))
        else:
            for i in active[0]:
                score = box_iou(actual[i], detected[index])
                if score >= min_iou:
                    candidates[i].append((-score, index))
        active[side].add(index)
    return [[j for _, j in sorted(row)] for row in candidates]


@dataclass(frozen=True, slots=True)
class ObjectBox:
    class_id: int
    box: Box

    def __post_init__(self) -> None:
        if (
            type(self.class_id) is not int
            or self.class_id < 0
            or not isinstance(self.box, Box)
        ):
            raise ValueError("Expected nonnegative integer class and validated box")


@dataclass(frozen=True, slots=True)
class ObjectPrediction:
    object: ObjectBox
    score: float

    def __post_init__(self) -> None:
        if (
            not isinstance(self.object, ObjectBox)
            or not _unit_number(self.score)
        ):
            raise ValueError("Expected validated object and finite score in [0,1]")


@dataclass(frozen=True, slots=True)
class Counts:
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    @property
    def precision(self) -> float | None:
        denominator = self.true_positives + self.false_positives
        return self.true_positives / denominator if denominator else None

    @property
    def recall(self) -> float | None:
        denominator = self.true_positives + self.false_negatives
        return self.true_positives / denominator if denominator else None

    @property
    def f1(self) -> float | None:
        denominator = (
            2 * self.true_positives + self.false_positives + self.false_negatives
        )
        return 2 * self.true_positives / denominator if denominator else None

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(
            self.true_positives + other.true_positives,
            self.false_positives + other.false_positives,
            self.false_negatives + other.false_negatives,
        )

    def as_dict(self) -> dict:
        return {
            "true_positives": self.true_positives,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
            "precision": self.precision,
            "recall": self.recall,
            "f1": self.f1,
        }


def _matching_support(adjacency: list[list[int]], matching: dict[int, int]) -> tuple[str, ...]:
    """Classify reference vertices across all maximum matchings, not one tie order."""
    # Alternating paths from unmatched references can move the unmatched
    # endpoint without changing cardinality. A matched reference outside
    # this reachable set must remain matched in every maximum matching.
    owners = {right: left for left, right in matching.items()}
    queue = [i for i, neighbors in enumerate(adjacency) if neighbors and i not in matching]
    reachable = set(queue)
    for left in queue:
        for right in adjacency[left]:
            owner = owners[right]  # maximal cardinality excludes a free reachable right
            if owner not in reachable:
                reachable.add(owner)
                queue.append(owner)
    return tuple("impossible" if not neighbors else "ambiguous" if i in reachable else "forced"
                 for i, neighbors in enumerate(adjacency))


class ObjectEvaluator:
    """Accumulate counts only; callers supply synchronized reference/predicted frames.

    Call update with an empty prediction list for an annotated skipped frame
    when evaluating the end-to-end sampling policy. Do not silently drop it.
    """

    def __init__(
        self,
        min_iou: float = 0.5,
        score_threshold: float = 0.4,
        num_classes: int = 80,
        max_boxes_per_frame: int = 500,
    ) -> None:
        if (
            not _unit_number(min_iou)
            or min_iou == 0
            or not _unit_number(score_threshold)
            or type(num_classes) is not int
            or not 1 <= num_classes <= 1000
            or type(max_boxes_per_frame) is not int
            or not 1 <= max_boxes_per_frame <= 1000
        ):
            raise ValueError("Invalid object evaluation configuration")
        self.min_iou, self.score_threshold = min_iou, score_threshold
        self.num_classes, self.max_boxes_per_frame = num_classes, max_boxes_per_frame
        self.frames = 0
        self._counts: dict[int, Counts] = {}

    def update(
        self, reference: Sequence[ObjectBox], predicted: Sequence[ObjectPrediction]
    ) -> None:
        """Validate before mutation; match only within this frame and class."""
        self._update(reference, predicted, with_support=False)

    def update_with_support(
        self, reference: Sequence[ObjectBox], predicted: Sequence[ObjectPrediction]
    ) -> tuple[str, ...]:
        """Update the same counts and return support in original reference order.

        Forced, ambiguous and impossible refer to all maximum matchings of
        this frame only. They are not object identities across frames.
        """
        result = self._update(reference, predicted, with_support=True)
        assert result is not None
        return result

    def _update(
        self, reference: Sequence[ObjectBox], predicted: Sequence[ObjectPrediction],
        *, with_support: bool,
    ) -> tuple[str, ...] | None:
        if max(len(reference), len(predicted)) > self.max_boxes_per_frame:
            raise ValueError("Frame exceeds box evaluation capacity")
        if any(
            not isinstance(o, ObjectBox) or o.class_id >= self.num_classes
            for o in reference
        ) or any(
            not isinstance(p, ObjectPrediction) or p.object.class_id >= self.num_classes
            for p in predicted
        ):
            raise ValueError(
                "Invalid annotation or class outside configured vocabulary"
            )
        refs: dict[int, list[Box]] = {}
        preds: dict[int, list[Box]] = {}
        for item in reference:
            refs.setdefault(item.class_id, []).append(item.box)
        for prediction in predicted:
            if prediction.score >= self.score_threshold:
                preds.setdefault(prediction.object.class_id, []).append(prediction.object.box)
        additions = {}
        support: dict[int, tuple[str, ...]] | None = {} if with_support else None
        for class_id in refs.keys() | preds.keys():
            actual, detected = refs.get(class_id, []), preds.get(class_id, [])
            tp = 0
            # Missing/filtered predictions are common under selective inference.
            # They still count as FN; no graph is needed when either side is empty.
            if actual and detected:
                if actual == detected or (
                    len(actual) == len(detected) and Counter(actual) == Counter(detected)
                ):
                    # Equal multisets have a perfect one-to-one matching
                    # with IoU 1, including duplicates and permutations.
                    # Only counts are exposed; no pair identities are reported.
                    tp = len(actual)
                    if support is not None:
                        support[class_id] = ("forced",) * len(actual)
                else:
                    adjacency = _box_adjacency(actual, detected, self.min_iou)
                    matching = _maximum_matching(adjacency)
                    tp = len(matching)
                    if support is not None:
                        support[class_id] = _matching_support(adjacency, matching)
            elif support is not None and actual:
                support[class_id] = ("impossible",) * len(actual)
            additions[class_id] = Counts(tp, len(detected) - tp, len(actual) - tp)
        result = None
        if support is not None:
            cursors = {key: iter(values) for key, values in support.items()}
            result = tuple(next(cursors[item.class_id]) for item in reference)
        for class_id, counts in additions.items():
            self._counts[class_id] = self._counts.get(class_id, Counts()) + counts
        self.frames += 1
        return result

    def merge(self, other: "ObjectEvaluator") -> None:
        """Sum disjoint evaluations without repeating matching or averaging ratios.

        Callers must ensure that the inputs are disjoint; no frame IDs are kept.
        Reject incompatible configurations before changing any counters.
        """
        fields = ("min_iou", "score_threshold", "num_classes", "max_boxes_per_frame")
        if (
            not isinstance(other, ObjectEvaluator)
            or other is self
            or any(getattr(self, field) != getattr(other, field) for field in fields)
        ):
            raise ValueError("Cannot merge incompatible or identical evaluators")
        for class_id, counts in other._counts.items():
            self._counts[class_id] = self._counts.get(class_id, Counts()) + counts
        self.frames += other.frames

    def summary(self) -> dict:
        micro = Counts()
        for counts in self._counts.values():
            micro = micro + counts
        return {
            "schema_version": 1,
            "frames_evaluated": self.frames,
            "matching": "maximum_cardinality_per_frame_and_class",
            "min_iou": self.min_iou,
            "score_threshold": self.score_threshold,
            "micro": micro.as_dict(),
            "per_class": {
                str(key): self._counts[key].as_dict() for key in sorted(self._counts)
            },
        }
