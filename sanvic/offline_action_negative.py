"""Offline negative-exposure metric for independently reviewed action trials."""

from collections.abc import Iterable
from dataclasses import dataclass

from .offline_action_evaluation import ActionTrial, _Coverage, _intersection


@dataclass(frozen=True, slots=True)
class NegativeExposure:
    reviewed_negative_ns: int = 0
    observed_negative_ns: int = 0
    false_alerts: int = 0
    unsupported_false_alerts: int = 0

    @property
    def false_alerts_per_reviewed_negative_hour(self) -> float | None:
        if not self.reviewed_negative_ns:
            return None
        return self.false_alerts * 3_600_000_000_000 / self.reviewed_negative_ns


def evaluate_negative_exposure(trials: Iterable[ActionTrial]) -> NegativeExposure:
    """Use exhaustive independent review, not model abstention, to define negatives.

    Pass each clip once, or its disjoint partitioned trials once, never both.
    Count only predictions fully within reviewed background. Mixed and unknown
    predictions remain in the general action report; this is a separate metric.
    Unsupported predictions wholly inside reviewed background count as alerts.
    """
    reviewed_ns = observed_ns = alerts = unsupported = 0
    sessions: set[str] = set()
    for trial in trials:
        if type(trial) is not ActionTrial or trial.session in sessions:
            raise ValueError('Invalid or repeated session')
        sessions.add(trial.session)
        reviewed = _Coverage(trial.reviewed, trial.duration_ns)
        observed = _Coverage(trial.observed, trial.duration_ns)
        positives = _Coverage(tuple(x.span for x in trial.reference), trial.duration_ns)
        reviewed_ns += reviewed.total - positives.total
        observed_ns += _intersection(reviewed, observed) - _intersection(positives, observed)
        i = 0
        for prediction in trial.predicted:
            start, end = prediction.span.start_ns, prediction.span.end_ns
            if prediction.confirmation_ns >= end:
                raise ValueError('Negative exposure requires strict exclusive ends')
            while i < len(positives.spans) and positives.spans[i].end_ns <= start:
                i += 1
            if i < len(positives.spans) and positives.spans[i].start_ns < end:
                continue
            if not reviewed.contains(start, end, prediction.confirmation_ns):
                continue
            alerts += 1
            unsupported += not observed.contains(start, end, prediction.confirmation_ns)
    return NegativeExposure(reviewed_ns, observed_ns, alerts, unsupported)
