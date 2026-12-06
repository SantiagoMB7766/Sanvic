"""Incremental visual-change episodes; no action or incident classification."""

from dataclasses import dataclass
import math
from typing import Literal

from .evaluation import Interval


EndReason = Literal['quiet', 'observation_gap', 'stream_end']


@dataclass(frozen=True, slots=True)
class EpisodeSettings:
    motion_threshold: float = 0.004
    quiet_seconds: float = 1.5
    max_gap_seconds: float = 1.0
    min_motion_observations: int = 2

    def __post_init__(self) -> None:
        if (not all(math.isfinite(value) for value in (
                self.motion_threshold, self.quiet_seconds, self.max_gap_seconds))
                or not 0 < self.motion_threshold <= 1 or self.quiet_seconds < 0
                or self.max_gap_seconds <= 0
                or type(self.min_motion_observations) is not int
                or self.min_motion_observations < 1):
            raise ValueError('Invalid episode settings')


@dataclass(frozen=True, slots=True)
class VisualEpisode:
    interval: Interval
    peak_motion: float
    motion_observations: int
    end_reason: EndReason


class EpisodeSegmenter:
    """Keep one candidate in O(1) space and emit each completed episode once.

    Feed every processed frame, including frames not selected for JPEG storage.
    Duplicate timestamps are ignored (first observation wins). Gaps greater
    than max_gap_seconds close at the last observed timestamp, before consuming
    the next observation. finish() never extrapolates beyond observed data.
    """

    def __init__(self, settings: EpisodeSettings | None = None) -> None:
        self.settings = settings if settings is not None else EpisodeSettings()
        self._last_time: float | None = None
        self._start: float | None = None
        self._last_motion = 0.0
        self._peak_motion = 0.0
        self._motion_observations = 0
        self._finished = False

    def update(self, now: float, motion: float) -> VisualEpisode | None:
        """Consume a nonnegative timestamp and a change fraction in [0, 1]."""
        if self._finished:
            raise RuntimeError('Cannot update a finished episode stream')
        if (not math.isfinite(now) or now < 0
                or (self._last_time is not None and now < self._last_time)
                or not math.isfinite(motion) or not 0 <= motion <= 1):
            raise ValueError('Expected monotonic finite time and a motion fraction in [0, 1]')
        if now == self._last_time:
            return None

        completed = None
        if self._last_time is not None and now - self._last_time > self.settings.max_gap_seconds:
            completed = self._complete(self._last_time, 'observation_gap')

        if motion >= self.settings.motion_threshold:
            if self._start is None:
                self._start = now
            self._last_motion = now
            self._motion_observations += 1
            self._peak_motion = max(self._peak_motion, motion)
        elif self._start is not None and now - self._last_motion >= self.settings.quiet_seconds:
            completed = self._complete(now, 'quiet')
        self._last_time = now
        return completed

    def finish(self) -> VisualEpisode | None:
        """Close at the last frame (also for early stop); repeated calls are inert."""
        if self._finished:
            return None
        self._finished = True
        if self._last_time is None:
            return None
        return self._complete(self._last_time, 'stream_end')

    def _complete(self, end: float, reason: EndReason) -> VisualEpisode | None:
        episode = None
        if (self._start is not None and end > self._start
                and self._motion_observations >= self.settings.min_motion_observations):
            episode = VisualEpisode(Interval(self._start, end), self._peak_motion,
                                    self._motion_observations, reason)
        self._start = None
        self._peak_motion = 0.0
        self._motion_observations = 0
        return episode
