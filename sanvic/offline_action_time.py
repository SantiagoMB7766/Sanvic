"""Offline causal segmentation of externally supplied action scores, not inference."""
from dataclasses import dataclass
from typing import Literal

from .temporal import MAX_NS, ObservationRef

EndReason = Literal['gap', 'uncertain', 'change', 'timestamp_conflict', 'stream_end']


def _positive_int(value: int) -> bool:
    return type(value) is int and 0 < value <= MAX_NS


def _score(value: float) -> bool:
    return type(value) in (int, float) and 0 <= value <= 1


@dataclass(frozen=True, slots=True)
class ActionTimeSettings:
    classes: int
    min_score: float
    min_margin: float
    min_span_ns: int
    min_observations: int
    max_gap_ns: int

    def __post_init__(self) -> None:
        if (type(self.classes) is not int or not 2 <= self.classes <= 32
                or not _score(self.min_score) or self.min_score == 0
                or not _score(self.min_margin) or self.min_margin == 0
                or not _positive_int(self.min_span_ns)
                or not _positive_int(self.min_observations) or self.min_observations < 2
                or not _positive_int(self.max_gap_ns)):
            raise ValueError('Invalid action time settings')


@dataclass(frozen=True, slots=True)
class ConfirmedAction:
    label: int
    first: ObservationRef
    confirmation: ObservationRef


@dataclass(frozen=True, slots=True)
class ActionRun:
    action: ConfirmedAction
    last: ObservationRef
    observations: int
    reason: EndReason


@dataclass(frozen=True, slots=True)
class ActionUpdate:
    confirmed: ConfirmedAction | None = None
    completed: ActionRun | None = None


class ActionTimeSegmenter:
    """One offline session/score stream, no retained frames or identity claims.

    Scores need not be probabilities. A missing or ambiguous observation breaks
    a run. Equal timestamps never add support; conflicting ties break a run.
    Brackets describe observed endpoints, not continuous physical verification.
    A causal confirmation is emitted once, then a completed bracket on closure.
    """

    def __init__(self, settings: ActionTimeSettings) -> None:
        if type(settings) is not ActionTimeSettings:
            raise ValueError('Expected action time settings')
        self._settings = settings
        self._previous: ObservationRef | None = None
        self._finished = False
        self._label: int | None = None
        self._first: ObservationRef | None = None
        self._last: ObservationRef | None = None
        self._count = 0
        self._confirmation: ConfirmedAction | None = None

    def _winner(self, scores: tuple[float, ...] | None) -> int | None:
        if scores is None:
            return None
        if (type(scores) is not tuple or len(scores) != self._settings.classes
                or not all(_score(s) for s in scores)):
            raise ValueError('Invalid action scores')
        best = second = -1.
        label = 0
        for i, score in enumerate(scores):
            if score > best:
                second, best, label = best, score, i
            elif score > second:
                second = score
        if best < self._settings.min_score or best - second < self._settings.min_margin:
            return None
        return label

    def _close(self, reason: EndReason) -> ActionRun | None:
        completed = None
        if self._confirmation is not None and self._last is not None:
            completed = ActionRun(self._confirmation, self._last, self._count, reason)
        self._label = self._first = self._last = self._confirmation = None
        self._count = 0
        return completed

    def update(self, ref: ObservationRef, scores: tuple[float, ...] | None) -> ActionUpdate:
        if self._finished:
            raise RuntimeError('Action stream already finished')
        if type(ref) is not ObservationRef:
            raise ValueError('Invalid observation')
        prev = self._previous
        if prev is not None and (ref.session_id != prev.session_id
                or ref.frame_index <= prev.frame_index or ref.timestamp_ns < prev.timestamp_ns):
            raise ValueError('Mixed session or nonmonotonic observation')
        label = self._winner(scores)
        self._previous = ref
        if prev is not None and ref.timestamp_ns == prev.timestamp_ns:
            if label != self._label or label is None:
                return ActionUpdate(completed=self._close('timestamp_conflict'))
            return ActionUpdate()
        completed = None
        if prev is not None and ref.timestamp_ns - prev.timestamp_ns > self._settings.max_gap_ns:
            completed = self._close('gap')
        if label is None:
            return ActionUpdate(completed=completed or self._close('uncertain'))
        if self._label is not None and label != self._label:
            completed = self._close('change')
        if self._first is None:
            self._first = ref
            self._label = label
        self._last = ref
        self._count += 1
        confirmed = None
        if (self._confirmation is None and self._count >= self._settings.min_observations
                and ref.timestamp_ns - self._first.timestamp_ns >= self._settings.min_span_ns):
            confirmed = self._confirmation = ConfirmedAction(label, self._first, ref)
        return ActionUpdate(confirmed, completed)

    def finish(self) -> ActionRun | None:
        """End at last supportive observation, never at an invented future time."""
        if self._finished:
            return None
        self._finished = True
        return self._close('stream_end')
