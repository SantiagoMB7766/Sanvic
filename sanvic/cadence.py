"""O(1) inference admission on observation timestamps, without frame retention."""

from dataclasses import asdict, dataclass
import math


def _finite_number(value: object) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class BurstSettings:
    baseline_fps: float = 1
    peak_fps: float = 5
    capacity: int = 2
    burst_seconds: float = 0.4
    cooldown_seconds: float = 2
    motion_threshold: float = 0.004
    max_gap_seconds: float = 1

    def __post_init__(self) -> None:
        values = (
            self.baseline_fps,
            self.peak_fps,
            self.burst_seconds,
            self.cooldown_seconds,
            self.motion_threshold,
            self.max_gap_seconds,
        )
        if (
            any(not _finite_number(v) for v in values)
            or not 0 < self.baseline_fps <= self.peak_fps <= 60
            or type(self.capacity) is not int
            or not 1 <= self.capacity <= 8
            or not 0 < self.burst_seconds <= self.cooldown_seconds <= 3600
            or not 0 < self.motion_threshold <= 1
            or not 0 < self.max_gap_seconds <= 3600
        ):
            raise ValueError("Invalid bounded burst settings")


class BurstCadence:
    """Share a token bucket between baseline and onset-triggered admissions.

    Capacity C and refill r bound admissions over elapsed observation time by
    C+r*t (up to floating-point rounding); all admissions also respect peak_fps
    with a 1 ns comparison tolerance. This is not a wall-time CPU/energy cap.
    One admission reserves one attempt, even if the caller's detector fails.
    """

    def __init__(self, settings: BurstSettings | None = None) -> None:
        self.settings = settings if settings is not None else BurstSettings()
        self._tokens = float(self.settings.capacity)
        self._last_time: float | None = None
        self._last_admission: float | None = None
        self._trigger: float | None = None
        self._last_trigger: float | None = None
        self._moving = False
        self.observed_frames = self.admissions = self.baseline_admissions = 0
        self.burst_admissions = self.motion_onsets = self.triggered_windows = 0
        self.cooldown_rejections = self.peak_rejections = self.budget_rejections = 0
        self.duplicate_frames = self.observation_gaps = 0

    def allow(self, now: float, motion: float, selected: bool) -> bool:
        """Observe every frame. Invalid inputs never alter the controller state.

        Baseline attempts require JPEG selection; a live burst can admit any
        frame. Duplicate timestamps are ignored and do not change motion state.
        """
        if (
            not _finite_number(now)
            or now < 0
            or (self._last_time is not None and now < self._last_time)
            or not _finite_number(motion)
            or not 0 <= motion <= 1
            or type(selected) is not bool
        ):
            raise ValueError(
                "Expected finite monotonic time, motion in [0,1] and boolean selection"
            )
        if now == self._last_time:
            self.duplicate_frames += 1
            return False
        cfg = self.settings
        if self._last_time is not None:
            elapsed = now - self._last_time
            self._tokens = min(
                cfg.capacity,
                self._tokens + min(cfg.capacity, elapsed * cfg.baseline_fps),
            )
            if elapsed > cfg.max_gap_seconds:
                self._moving, self._trigger = False, None
                self.observation_gaps += 1
        moving = motion >= cfg.motion_threshold
        if moving and not self._moving:
            self.motion_onsets += 1
            if (
                self._last_trigger is None
                or now - self._last_trigger >= cfg.cooldown_seconds
            ):
                self._trigger = self._last_trigger = now
                self.triggered_windows += 1
            else:
                self.cooldown_rejections += 1
        self._moving, self._last_time = moving, now
        self.observed_frames += 1
        since = math.inf if self._last_admission is None else now - self._last_admission
        baseline = selected and since + 1e-9 >= 1 / cfg.baseline_fps
        burst = self._trigger is not None and now - self._trigger < cfg.burst_seconds
        if not (baseline or burst):
            return False
        if since + 1e-9 < 1 / cfg.peak_fps:
            self.peak_rejections += 1
            return False
        if self._tokens < 1:
            self.budget_rejections += 1
            return False
        self._tokens -= 1
        self._last_admission = now
        self.admissions += 1
        if baseline:
            self.baseline_admissions += 1
        else:
            self.burst_admissions += 1
        return True

    def summary(self) -> dict:
        return {
            "kind": "motion_burst",
            "settings": asdict(self.settings),
            "tokens_remaining": self._tokens,
            "counters": {
                key: getattr(self, key)
                for key in (
                    "observed_frames",
                    "admissions",
                    "baseline_admissions",
                    "burst_admissions",
                    "motion_onsets",
                    "triggered_windows",
                    "cooldown_rejections",
                    "peak_rejections",
                    "budget_rejections",
                    "duplicate_frames",
                    "observation_gaps",
                )
            },
        }
