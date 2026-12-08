"""One-to-one temporal event evaluation for controlled experiments.

Intervals are half-open in seconds. A predicted event must overlap a reference
and meet the chosen temporal IoU threshold. Matching maximizes the number of eligible one-to-one pairs.
"""

from dataclasses import dataclass
import math
from statistics import mean
from collections import deque
from collections.abc import Sequence


@dataclass(frozen=True, slots=True)
class Interval:
    start: float
    end: float

    def __post_init__(self) -> None:
        if not (
            math.isfinite(self.start)
            and math.isfinite(self.end)
            and 0 <= self.start < self.end
        ):
            raise ValueError("Expected finite, nonnegative, nonempty interval")


def temporal_iou(a: Interval, b: Interval) -> float:
    """An overlapping pair has a contiguous union equal to its enclosing hull.

    With finite nonnegative endpoints that subtraction cannot overflow, unlike
    adding the two durations. For disjoint pairs the zero numerator yields zero.
    """
    overlap = max(0.0, min(a.end, b.end) - max(a.start, b.start))
    return overlap / (max(a.end, b.end) - min(a.start, b.start))


@dataclass(frozen=True, slots=True)
class EventMetrics:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float | None
    recall: float | None
    mean_late_start_seconds: float | None
    false_positives_per_hour: float


def _maximum_matching(adjacency: list[list[int]]) -> dict[int, int]:
    """Find a maximum-cardinality bipartite matching without recursion.

    Each search starts at an unmatched reference and reverses an augmenting
    path if it reaches an unmatched prediction. The order is deterministic;
    this maximizes cardinality, not the sum of IoU scores.
    """
    left_to_right: dict[int, int] = {}
    right_to_left: dict[int, int] = {}
    for root, neighbors in enumerate(adjacency):
        if not neighbors:
            continue
        # BFS would inspect all of the root's edges before visiting any
        # queued owner. A free neighbor therefore gives the same one-edge
        # augmenting path, including the original tie order.
        for right in neighbors:
            if right not in right_to_left:
                left_to_right[root] = right
                right_to_left[right] = root
                break
        else:
            right = None
        if right is not None:
            continue
        # A failed search proves all reached right vertices are occupied
        # and their owners cannot reach a free right. Future augmentations
        # cannot enter that closed region. Mark their owners as -1 in the
        # reverse map (the final left_to_right map remains intact).
        if len(neighbors) == 1 and right_to_left[neighbors[0]] == -1:
            continue
        parent_right: dict[int, int] = {}
        queue = deque()
        for right in neighbors:
            owner = right_to_left[right]
            if owner != -1 and right not in parent_right:
                parent_right[right] = root
                queue.append(owner)
        free_right = None
        while queue and free_right is None:
            left = queue.popleft()
            for right in adjacency[left]:
                if right in parent_right:
                    continue
                owner = right_to_left.get(right)
                if owner == -1:
                    continue
                parent_right[right] = left
                if owner is None:
                    free_right = right
                    break
                # Each matched left has just one matched right. Since
                # each right is visited once, its owner is queued once.
                queue.append(owner)
        if free_right is None:
            for right in parent_right:
                right_to_left[right] = -1
        while free_right is not None:
            left = parent_right[free_right]
            previous = left_to_right.get(left)
            left_to_right[left] = free_right
            right_to_left[free_right] = left
            free_right = previous
    return left_to_right


def _direct_adjacency(
    reference: Sequence[Interval], predicted: Sequence[Interval], min_iou: float
) -> list[list[int]]:
    adjacency = []
    for actual in reference:
        candidates = []
        for j, detected in enumerate(predicted):
            score = temporal_iou(actual, detected)
            if score >= min_iou:
                candidates.append((-score, j))
        adjacency.append([j for _, j in sorted(candidates)])
    return adjacency


def _event_adjacency(
    reference: Sequence[Interval], predicted: Sequence[Interval], min_iou: float
) -> list[list[int]]:
    """Enumerate positive overlaps only; preserve exact IoU and tie ordering."""
    pairs = len(reference) * len(predicted)
    if pairs < 4096:
        return _direct_adjacency(reference, predicted, min_iou)

    # End before start at equal timestamps: half-open intervals touching
    # at an endpoint have no overlap. Side and index break remaining ties.
    endpoints = sorted(
        (timestamp, kind, side, index)
        for side, intervals in enumerate((reference, predicted))
        for index, interval in enumerate(intervals)
        for timestamp, kind in ((interval.end, 0), (interval.start, 1))
    )

    # Count overlaps without evaluating any IoU. Dense workloads are better
    # served by the original row-at-a-time path, which also retains fewer
    # intermediate score tuples. Stop counting as soon as the limit is met.
    active_counts = [0, 0]
    overlaps = 0
    for _, kind, side, _ in endpoints:
        if kind:
            overlaps += active_counts[1 - side]
            if overlaps > pairs // 4:
                return _direct_adjacency(reference, predicted, min_iou)
            active_counts[side] += 1
        else:
            active_counts[side] -= 1

    active: tuple[set[int], set[int]] = (set(), set())
    candidates: list[list[tuple[float, int]]] = [[] for _ in reference]
    for _, kind, side, index in endpoints:
        if not kind:
            active[side].remove(index)
            continue
        if side == 0:
            for j in active[1]:
                score = temporal_iou(reference[index], predicted[j])
                if score >= min_iou:
                    candidates[index].append((-score, j))
        else:
            for i in active[0]:
                score = temporal_iou(reference[i], predicted[index])
                if score >= min_iou:
                    candidates[i].append((-score, index))
        active[side].add(index)
    return [[j for _, j in sorted(row)] for row in candidates]


def evaluate_events(
    reference: Sequence[Interval],
    predicted: Sequence[Interval],
    duration: float,
    min_iou: float = 0.3,
) -> EventMetrics:
    """Evaluate event intervals (not people); undefined ratios return None.

    Intended for small offline benchmark sets. Maximize valid matches; prefer
    higher IoU locally with stable input-order ties. Unmatched predictions
    count as false positives.
    """
    if not math.isfinite(duration) or duration <= 0 or not 0 < min_iou <= 1:
        raise ValueError("Invalid duration or IoU threshold")
    if any(
        event.end > duration for events in (reference, predicted) for event in events
    ):
        raise ValueError("Event outside observation period")
    adjacency = _event_adjacency(reference, predicted, min_iou)
    matches = _maximum_matching(adjacency)
    delays = [
        max(0.0, predicted[j].start - reference[i].start) for i, j in matches.items()
    ]
    tp = len(matches)
    fp = len(predicted) - tp
    fn = len(reference) - tp
    rate = fp * 3600 / duration
    if not math.isfinite(rate):
        raise ValueError("False-positive rate exceeds finite numeric range")
    return EventMetrics(
        tp,
        fp,
        fn,
        tp / len(predicted) if predicted else None,
        tp / len(reference) if reference else None,
        mean(delays) if delays else None,
        rate,
    )
