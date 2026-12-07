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
        # A single occupied edge whose owner also has only that edge
        # cannot start an augmenting path.
        if len(neighbors) == 1 and len(adjacency[right_to_left[neighbors[0]]]) == 1:
            continue
        # No direct free edge: initialize BFS just after visiting the root.
        # Distinct occupied right vertices have distinct matched owners.
        parent_right = dict.fromkeys(neighbors, root)
        queue = deque(right_to_left[right] for right in parent_right)
        seen_left = {root, *queue}
        free_right = None
        while queue and free_right is None:
            left = queue.popleft()
            for right in adjacency[left]:
                if right in parent_right:
                    continue
                parent_right[right] = left
                owner = right_to_left.get(right)
                if owner is None:
                    free_right = right
                    break
                if owner not in seen_left:
                    seen_left.add(owner)
                    queue.append(owner)
        while free_right is not None:
            left = parent_right[free_right]
            previous = left_to_right.get(left)
            left_to_right[left] = free_right
            right_to_left[free_right] = left
            free_right = previous
    return left_to_right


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
    adjacency = []
    for actual in reference:
        candidates = []
        for j, detected in enumerate(predicted):
            score = temporal_iou(actual, detected)
            if score >= min_iou:
                candidates.append((-score, j))
        adjacency.append([j for _, j in sorted(candidates)])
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
