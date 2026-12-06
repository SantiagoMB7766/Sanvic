from dataclasses import dataclass
import math
import cv2
import numpy as np
from .buffer import RingBuffer

@dataclass(frozen=True, slots=True)
class Settings:
    idle_fps: float = 2
    active_fps: float = 10
    motion_threshold: float = .004
    hold_seconds: float = 1.5
    width: int = 320
    buffer_seconds: float = 10
    buffer_bytes: int = 8 * 1024 * 1024
    jpeg_quality: int = 70
    height: int = 320

    def __post_init__(self) -> None:
        values = (self.idle_fps, self.active_fps, self.motion_threshold, self.hold_seconds, self.buffer_seconds)
        integers = (self.width, self.height, self.buffer_bytes, self.jpeg_quality)
        if (not all(type(x) is int for x in integers)
                or not all(math.isfinite(x) for x in values)
                or not (0 < self.idle_fps <= self.active_fps <= 60
                        and 0 < self.motion_threshold <= 1 and self.hold_seconds >= 0
                        and 64 <= self.width <= 4096 and 64 <= self.height <= 4096
                        and self.buffer_seconds > 0 and self.buffer_bytes > 0
                        and 1 <= self.jpeg_quality <= 100)):
            raise ValueError('Invalid engine settings')

class Engine:
    """Scene change baseline; not a human action or incident classifier."""
    def __init__(self, settings: Settings):
        self.cfg = settings
        self.buffer = RingBuffer(settings.buffer_seconds, settings.buffer_bytes)
        self.previous = None
        self.active_until = -math.inf
        self.last_sample = -math.inf
        self.last_time = -math.inf
        self.frames = self.samples = self.active_frames = self.peak_bytes = self.dropped = 0

    def process(self, frame: np.ndarray, now: float) -> dict:
        if not math.isfinite(now) or now < 0 or now < self.last_time:
            raise ValueError('Time must be finite and monotonic')
        if (not isinstance(frame, np.ndarray) or frame.dtype != np.uint8
                or frame.ndim != 3 or frame.shape[2] != 3
                or frame.shape[0] == 0 or frame.shape[1] == 0):
            raise ValueError('Expected a nonempty uint8 BGR frame with three channels')
        height, width = frame.shape[:2]
        # Bound both axes: width alone leaves portrait inputs unbounded.
        scale = min(1.0, self.cfg.width / width, self.cfg.height / height)
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        small = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5,5), 0)
        # Input rejection or preprocessing failure must not advance the stream.
        self.last_time = now
        self.frames += 1
        self.buffer.expire(now)
        motion = 0.0
        if self.previous is not None and self.previous.shape == gray.shape:
            motion = float(np.count_nonzero(cv2.absdiff(gray, self.previous) > 24) / gray.size)
        self.previous = gray
        if motion >= self.cfg.motion_threshold:
            self.active_until = now + self.cfg.hold_seconds
        active = now <= self.active_until
        self.active_frames += int(active)
        target = self.cfg.active_fps if active else self.cfg.idle_fps
        sampled = now - self.last_sample + 1e-9 >= 1/target
        if sampled:
            self.last_sample = now
            self.samples += 1
            ok, encoded = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality])
            if not ok or not self.buffer.append(now, encoded.tobytes()):
                self.dropped += 1
            self.peak_bytes = max(self.peak_bytes, self.buffer.bytes_used)
        return {'motion': motion, 'active': active, 'sampled': sampled, 'buffer_bytes': self.buffer.bytes_used, 'buffer_items': len(self.buffer)}

    def stats(self):
        return {'input_frames': self.frames, 'sampled_frames': self.samples,
                'active_frames': self.active_frames, 'peak_buffer_payload_bytes': self.peak_bytes,
                'buffer_drops': self.dropped, 'sample_fraction': self.samples/max(1,self.frames)}
