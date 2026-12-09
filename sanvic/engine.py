from dataclasses import dataclass
import math
import cv2
import numpy as np
from .buffer import RingBuffer
from .images import bgr_frame_size
from .cadence import _finite_number


def _compensated_motion(gray: np.ndarray, previous: np.ndarray) -> tuple[float, int]:
    """Remove a sampled median brightness shift, assuming a majority background.

    At most 32x32 signed samples; never subtract uint8 values in-place. The
    spatial grid is deterministic and is not an estimate of semantic activity.
    """
    sy, sx = ((n + 31) // 32 for n in gray.shape)
    sample = np.subtract(
        gray[::sy, ::sx], previous[::sy, ::sx], dtype=np.int16
    ).ravel()
    middle = (sample.size - 1) // 2
    # The signed difference is private; selecting in place keeps the same
    # lower median, including even sample counts, without a second partition array.
    sample.partition(middle)
    offset = int(sample[middle])
    if offset:
        delta = cv2.subtract(gray, previous, dtype=cv2.CV_16S)
        difference = cv2.absdiff(delta, offset)
    else:
        difference = cv2.absdiff(gray, previous)
    return float(np.count_nonzero(difference > 24) / gray.size), offset


@dataclass(frozen=True, slots=True)
class Settings:
    idle_fps: float = 2
    active_fps: float = 10
    motion_threshold: float = 0.004
    hold_seconds: float = 1.5
    width: int = 320
    buffer_seconds: float = 10
    buffer_bytes: int = 8 * 1024 * 1024
    jpeg_quality: int = 70
    height: int = 320
    compensate_illumination: bool = False
    max_gap_seconds: float | None = None

    def __post_init__(self) -> None:
        if type(self.compensate_illumination) is not bool or (
            self.max_gap_seconds is not None
            and (
                not _finite_number(self.max_gap_seconds)
                or not 0 < self.max_gap_seconds <= 3600
            )
        ):
            raise ValueError("Invalid motion compensation or gap setting")
        values = (
            self.idle_fps,
            self.active_fps,
            self.motion_threshold,
            self.hold_seconds,
            self.buffer_seconds,
        )
        integers = (self.width, self.height, self.buffer_bytes, self.jpeg_quality)
        if (
            not all(type(x) is int for x in integers)
            or not all(_finite_number(x) for x in values)
            or not (
                0 < self.idle_fps <= self.active_fps <= 60
                and 0 < self.motion_threshold <= 1
                and self.hold_seconds >= 0
                and 64 <= self.width <= 4096
                and 64 <= self.height <= 4096
                and self.buffer_seconds > 0
                and self.buffer_bytes > 0
                and 1 <= self.jpeg_quality <= 100
            )
        ):
            raise ValueError("Invalid engine settings")


class Engine:
    """Scene change baseline; not a human action or incident classifier."""

    def __init__(self, settings: Settings):
        self.cfg = settings
        self.buffer = RingBuffer(settings.buffer_seconds, settings.buffer_bytes)
        self.previous = None
        self.active_until = -math.inf
        self.last_sample = -math.inf
        self.last_time = -math.inf
        self.frames = self.samples = self.active_frames = self.peak_bytes = (
            self.dropped
        ) = 0
        self.gap_resets = self.compensated_frames = 0

    def process(self, frame: np.ndarray, now: float) -> dict:
        if not _finite_number(now) or now < 0 or now < self.last_time:
            raise ValueError("Time must be finite and monotonic")
        height, width = bgr_frame_size(frame)
        # Bound both axes: width alone leaves portrait inputs unbounded.
        scale = min(1.0, self.cfg.width / width, self.cfg.height / height)
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        small = (frame if size == (width, height) else
                 cv2.resize(frame, size, interpolation=cv2.INTER_AREA))
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        gap = (
            self.cfg.max_gap_seconds is not None
            and self.last_time != -math.inf
            and now - self.last_time > self.cfg.max_gap_seconds
        )
        motion, shift = 0.0, 0
        if self.previous is not None and self.previous.shape == gray.shape and not gap:
            if self.cfg.compensate_illumination:
                motion, shift = _compensated_motion(gray, self.previous)
            else:
                motion = float(
                    np.count_nonzero(cv2.absdiff(gray, self.previous) > 24) / gray.size
                )
        # Input rejection or preprocessing failure must not advance the stream.
        self.last_time = now
        self.frames += 1
        self.buffer.expire(now)
        if gap:
            self.active_until = -math.inf
            self.gap_resets += 1
        self.compensated_frames += int(shift != 0)
        self.previous = gray
        if motion >= self.cfg.motion_threshold:
            self.active_until = now + self.cfg.hold_seconds
        active = now <= self.active_until
        self.active_frames += int(active)
        target = self.cfg.active_fps if active else self.cfg.idle_fps
        sampled = now - self.last_sample + 1e-9 >= 1 / target
        if sampled:
            self.last_sample = now
            self.samples += 1
            ok, encoded = cv2.imencode(
                ".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality]
            )
            if not ok or not self.buffer.append(now, encoded.tobytes()):
                self.dropped += 1
            self.peak_bytes = max(self.peak_bytes, self.buffer.bytes_used)
        return {
            "motion": motion,
            "active": active,
            "sampled": sampled,
            "buffer_bytes": self.buffer.bytes_used,
            "buffer_items": len(self.buffer),
            "illumination_shift": shift,
            "observation_gap": gap,
        }

    def stats(self):
        return {
            "input_frames": self.frames,
            "sampled_frames": self.samples,
            "active_frames": self.active_frames,
            "peak_buffer_payload_bytes": self.peak_bytes,
            "gap_resets": self.gap_resets,
            "illumination_compensated_frames": self.compensated_frames,
            "buffer_drops": self.dropped,
            "sample_fraction": self.samples / max(1, self.frames),
        }
