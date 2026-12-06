"""One-to-one temporal event evaluation for controlled experiments.

Intervals are half-open in seconds. A predicted event must overlap a reference
and meet the chosen temporal IoU threshold. The greedy policy is deterministic
and does not claim optimal matching in crowded scenes.
"""

from dataclasses import dataclass
import math
from statistics import mean
from collections.abc import Sequence


@dataclass(frozen=True, slots=True)
class Interval:
    start: float
    end: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.start) and math.isfinite(self.end)
                and 0 <= self.start < self.end):
            raise ValueError('Expected finite, nonnegative, nonempty interval')


def temporal_iou(a: Interval, b: Interval) -> float:
    overlap = max(0.0, min(a.end, b.end) - max(a.start, b.start))
    return overlap / (a.end - a.start + b.end - b.start - overlap)


@dataclass(frozen=True, slots=True)
class EventMetrics:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float | None
    recall: float | None
    mean_late_start_seconds: float | None
    false_positives_per_hour: float


def evaluate_events(reference: Sequence[Interval], predicted: Sequence[Interval],
                    duration: float, min_iou: float = 0.3) -> EventMetrics:
    """Evaluate event intervals (not people); undefined ratios return None.

    Intended for small offline benchmark sets. Match by descending IoU, with
    stable input-order ties. A duplicate prediction counts as a false positive.
    """
    if not math.isfinite(duration) or duration <= 0 or not 0 < min_iou <= 1:
        raise ValueError('Invalid duration or IoU threshold')
    if any(event.end > duration for events in (reference, predicted) for event in events):
        raise ValueError('Event outside observation period')
    candidates = []
    for i, actual in enumerate(reference):
        for j, detected in enumerate(predicted):
            score = temporal_iou(actual, detected)
            if score >= min_iou:
                candidates.append((-score, i, j))
    matched_reference: set[int] = set()
    matched_predictions: set[int] = set()
    delays: list[float] = []
    for _, i, j in sorted(candidates):
        if i in matched_reference or j in matched_predictions:
            continue
        matched_reference.add(i)
        matched_predictions.add(j)
        delays.append(max(0.0, predicted[j].start - reference[i].start))
    tp = len(matched_reference)
    fp = len(predicted) - tp
    fn = len(reference) - tp
    return EventMetrics(tp, fp, fn, tp / len(predicted) if predicted else None,
                        tp / len(reference) if reference else None,
                        mean(delays) if delays else None, fp * 3600 / duration)
