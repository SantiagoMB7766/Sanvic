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
    def __post_init__(self):
        values = (self.idle_fps, self.active_fps, self.motion_threshold, self.hold_seconds, self.buffer_seconds)
        if not all(math.isfinite(x) for x in values) or not (0 < self.idle_fps <= self.active_fps <= 60 and 0 < self.motion_threshold <= 1 and self.hold_seconds >= 0 and self.width >= 64 and self.buffer_seconds > 0 and self.buffer_bytes > 0 and 1 <= self.jpeg_quality <= 100):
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
        if not math.isfinite(now) or now < self.last_time:
            raise ValueError('Time must be finite and monotonic')
        self.last_time = now
        self.frames += 1
        self.buffer.expire(now)
        height, width = frame.shape[:2]
        w = min(width, self.cfg.width)
        small = cv2.resize(frame, (w, max(1, round(height*w/width))), interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5,5), 0)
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
