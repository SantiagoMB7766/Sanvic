"""Experimental delivery gate for lift/place scores on reader-backed observations."""

from dataclasses import dataclass
from typing import Literal

from .offline_action_time import ActionRun, ActionTimeSegmenter, ActionTimeSettings
from .temporal import MAX_NS, Interval, ObservationRef

Interruption = Literal["absent", "ambiguous", "occlusion", "error", "cut", "reset", "truncated"]
Boundary = Literal["uncovered", "gap", "frame_omitted", "timestamp_conflict", "session_mixed"]
Abstention = Interruption | Boundary | Literal["uncertain_scores", "stream_end"]


@dataclass(frozen=True, slots=True)
class ActionCandidate:
    block_index: int
    run: ActionRun
    interval: Interval


@dataclass(frozen=True, slots=True)
class ActionAbstention:
    block_index: int
    run: ActionRun
    reason: Abstention


class ActionProducer:
    """Accept an exclusive edge only from a contiguous, reader-backed cell.

    The caller supplies coverage and observation validity independently of
    model scores. It must report cuts and missing observations explicitly.
    A new producer instance represents a new clip.
    """

    def __init__(self, settings: ActionTimeSettings, duration_ns: int) -> None:
        if settings.classes != 2 or type(duration_ns) is not int or not 0 < duration_ns <= MAX_NS:
            raise ValueError("Expected two action classes and a positive clip duration")
        self._settings = settings
        self._duration_ns = duration_ns
        self._segmenter = ActionTimeSegmenter(settings)
        self._clip_session: str | None = None
        self._previous: ObservationRef | None = None
        self._last_clip_pts: int | None = None
        self._block_index = 0
        self._finished = False

    def _boundary(self, ref: ObservationRef, cell: Interval | None) -> Boundary | None:
        if self._clip_session is not None and ref.session_id != self._clip_session:
            return "session_mixed"
        if self._last_clip_pts is not None and ref.timestamp_ns <= self._last_clip_pts:
            return "timestamp_conflict"
        previous = self._previous
        if previous is None:
            return None
        elapsed = ref.timestamp_ns - previous.timestamp_ns
        if ref.frame_index <= previous.frame_index:
            return "timestamp_conflict"
        if ref.frame_index != previous.frame_index + 1:
            return "frame_omitted"
        if elapsed > self._settings.max_gap_ns:
            return "gap"
        if cell is None or (cell.start_ns, cell.end_ns) != (previous.timestamp_ns, ref.timestamp_ns):
            return "uncovered"
        return None

    def _break(self, reason: Abstention) -> ActionAbstention | None:
        completed = self._segmenter.finish()
        result = ActionAbstention(self._block_index, completed, reason) if completed else None
        self._segmenter = ActionTimeSegmenter(self._settings)
        self._previous = None
        self._block_index += 1
        return result

    def interrupt(self, reason: Interruption) -> ActionAbstention | None:
        """Break continuity without fabricating a frame or PTS."""
        if self._finished:
            raise RuntimeError("Action clip already finished")
        if reason not in ("absent", "ambiguous", "occlusion", "error", "cut", "reset", "truncated"):
            raise ValueError("Invalid interruption reason")
        return self._break(reason)

    def update(
        self,
        ref: ObservationRef,
        scores: tuple[float, float] | None,
        *,
        previous_cell: Interval | None = None,
    ) -> ActionCandidate | ActionAbstention | None:
        """Process a real observation. None scores means verified background."""
        if self._finished:
            raise RuntimeError("Action clip already finished")
        if type(ref) is not ObservationRef or ref.timestamp_ns > self._duration_ns:
            raise ValueError("Observation outside clip")
        if previous_cell is not None and type(previous_cell) is not Interval:
            raise ValueError("Expected a reader-backed coverage interval")
        if scores is not None and (
            type(scores) is not tuple or len(scores) != 2
            or any(type(score) not in (int, float) or not 0 <= score <= 1 for score in scores)
        ):
            raise ValueError("Invalid action scores")

        boundary = self._boundary(ref, previous_cell)
        interrupted = self._break(boundary) if boundary is not None else None
        if boundary in ("session_mixed", "timestamp_conflict"):
            return interrupted
        self._clip_session = ref.session_id
        self._last_clip_pts = ref.timestamp_ns
        if scores is not None:
            best, second = sorted(scores, reverse=True)
            if best < self._settings.min_score or best - second < self._settings.min_margin:
                return self._break("uncertain_scores") or interrupted

        update = self._segmenter.update(ref, scores)
        self._previous = ref
        run = update.completed
        if run is None:
            return interrupted
        return ActionCandidate(self._block_index, run, Interval(run.action.first.timestamp_ns, ref.timestamp_ns))

    def finish(self) -> ActionAbstention | None:
        """A last PTS without a corroborated closing observation never delivers."""
        self._finished = True
        run = self._segmenter.finish()
        return ActionAbstention(self._block_index, run, "stream_end") if run else None
