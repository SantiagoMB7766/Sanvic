"""Streaming coverage of contiguous annotated presence, not incident detection."""

from dataclasses import dataclass
import math
from .cadence import _finite_number


def _time(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class PresenceRun:
    start_frame: int
    end_frame_exclusive: int
    positive_frames: int
    observed_positive_frames: int
    start_seconds: float
    first_observation_frame: int | None
    first_observation_seconds: float | None
    left_censored: bool
    right_censored: bool
    end_reason: str = "negative_label"

    @property
    def first_observation_delay_seconds(self) -> float | None:
        if self.first_observation_seconds is None:
            return None
        return self.first_observation_seconds - self.start_seconds


class PresenceEvaluator:
    """One active annotated run and counters in O(1) space.

    Supply EVERY annotated frame, consecutively from zero, with strictly
    increasing observation timestamps. observed means either admission or a
    matched detection, as declared by the caller; never silently mix those uses.
    Returned runs may be streamed to a sink; no run/frame history is retained.
    Delays use labelled video time, not inference or alert delivery time.
    """

    def __init__(self, max_gap_seconds: float | None = None) -> None:
        if max_gap_seconds is not None and (
            not _finite_number(max_gap_seconds) or not 0 < max_gap_seconds <= 3600
        ):
            raise ValueError("Invalid presence observation gap threshold")
        self.max_gap_seconds = max_gap_seconds
        self.frames = self.positive_frames = self.observed_frames = 0
        self.observed_positive_frames = self.runs = self.observed_runs = 0
        self.left_censored_runs = self.right_censored_runs = 0
        self.observation_gaps = 0
        self._left_censored = False
        self._mean_delay = self._max_delay = 0.0
        self._last_time: float | None = None
        self._start: tuple[int, float] | None = None
        self._first: tuple[int, float] | None = None
        self._last_positive = self._run_frames = self._run_observed = 0
        self._finished = False

    def update(
        self, frame_index: int, timestamp: float, present: bool, observed: bool
    ) -> PresenceRun | None:
        """Reject invalid observations before changing counts or closing a run."""
        if self._finished:
            raise RuntimeError("Cannot update a finished presence evaluation")
        if (
            type(frame_index) is not int
            or frame_index != self.frames
            or not 0 <= frame_index < 2**63
            or not _time(timestamp)
            or (self._last_time is not None and timestamp <= self._last_time)
            or type(present) is not bool
            or type(observed) is not bool
        ):
            raise ValueError(
                "Expected consecutive frames, increasing time and boolean labels"
            )
        completed = None
        gap = (
            self.max_gap_seconds is not None
            and self._last_time is not None
            and timestamp - self._last_time > self.max_gap_seconds
        )
        if gap:
            self.observation_gaps += 1
            if self._start is not None:
                completed = self._close(True, "observation_gap")
        if present:
            if self._start is None:
                self._start = (frame_index, timestamp)
                self._left_censored = frame_index == 0 or gap
            if observed and self._first is None:
                self._first = (frame_index, timestamp)
            self._last_positive = frame_index
            self._run_frames += 1
            self._run_observed += int(observed)
        elif self._start is not None:
            completed = self._close(False)
        self.frames += 1
        self.positive_frames += int(present)
        self.observed_frames += int(observed)
        self.observed_positive_frames += int(present and observed)
        self._last_time = timestamp
        return completed

    def _close(
        self, right_censored: bool, reason: str = "negative_label"
    ) -> PresenceRun:
        start, start_time = self._start
        first_frame, first_time = (
            self._first if self._first is not None else (None, None)
        )
        run = PresenceRun(
            start,
            self._last_positive + 1,
            self._run_frames,
            self._run_observed,
            start_time,
            first_frame,
            first_time,
            self._left_censored,
            right_censored,
            reason,
        )
        self.runs += 1
        self.left_censored_runs += int(run.left_censored)
        self.right_censored_runs += int(run.right_censored)
        delay = run.first_observation_delay_seconds
        if delay is not None:
            self.observed_runs += 1
            # Online mean avoids overflowing a sum of finite nonnegative delays.
            self._mean_delay += (delay - self._mean_delay) / self.observed_runs
            self._max_delay = max(self._max_delay, delay)
        self._start = self._first = None
        self._run_frames = self._run_observed = 0
        return run

    def finish(self) -> PresenceRun | None:
        """Close an active run at the clip boundary, marking right censoring."""
        if self._finished:
            return None
        self._finished = True
        return self._close(True, "stream_end") if self._start is not None else None

    def merge(self, other: "PresenceEvaluator") -> None:
        """Sum finished, disjoint evaluations; caller guarantees equal semantics.

        No session IDs are retained to prove disjointness. Do not mix admission
        coverage and matched detections, or average per-session percentages.
        """
        if (
            not isinstance(other, PresenceEvaluator)
            or other is self
            or not self._finished
            or not other._finished
            or self.max_gap_seconds != other.max_gap_seconds
        ):
            raise ValueError("Merge requires distinct, finished presence evaluations")
        hits = self.observed_runs + other.observed_runs
        if other.observed_runs:
            if not self.observed_runs:
                self._mean_delay = other._mean_delay
            elif other.observed_runs > self.observed_runs:
                # Anchor at the heavier group: a weight near one can round
                # to one and cancel the smaller group's contribution.
                self._mean_delay = other._mean_delay + (
                    self._mean_delay - other._mean_delay
                ) * (self.observed_runs / hits)
            else:
                self._mean_delay += (other._mean_delay - self._mean_delay) * (
                    other.observed_runs / hits
                )
            self._max_delay = max(self._max_delay, other._max_delay)
        for field in (
            "frames",
            "positive_frames",
            "observed_frames",
            "observed_positive_frames",
            "runs",
            "observed_runs",
            "left_censored_runs",
            "right_censored_runs",
            "observation_gaps",
        ):
            setattr(self, field, getattr(self, field) + getattr(other, field))

    def summary(self) -> dict:
        if not self._finished:
            raise RuntimeError("Presence evaluation has not finished")
        return {
            "schema_version": 1,
            "max_gap_seconds": self.max_gap_seconds,
            "observation_gaps": self.observation_gaps,
            "boundary_basis": (
                "positive_annotation_frames_split_at_observation_gaps"
                if self.max_gap_seconds is not None
                else "contiguous_positive_annotation_frames"
            ),
            "delay_basis": "first_observed_video_timestamp_minus_first_positive_label",
            "frames_evaluated": self.frames,
            "positive_frames": self.positive_frames,
            "observed_frames": self.observed_frames,
            "observed_positive_frames": self.observed_positive_frames,
            "presence_runs": self.runs,
            "observed_presence_runs": self.observed_runs,
            "missed_presence_runs": self.runs - self.observed_runs,
            "left_censored_runs": self.left_censored_runs,
            "right_censored_runs": self.right_censored_runs,
            "presence_observation_fraction": self.observed_runs / self.runs
            if self.runs
            else None,
            "positive_frame_observation_fraction": (
                self.observed_positive_frames / self.positive_frames
                if self.positive_frames
                else None
            ),
            "mean_first_observation_delay_seconds": self._mean_delay
            if self.observed_runs
            else None,
            "max_first_observation_delay_seconds": self._max_delay
            if self.observed_runs
            else None,
        }
