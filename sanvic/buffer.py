from collections import deque
from dataclasses import dataclass
import math

@dataclass(frozen=True, slots=True)
class Sample:
    time: float
    data: bytes

class RingBuffer:
    """Single-threaded FIFO; payload bounded by age, bytes and item count."""
    def __init__(self, seconds: float, max_bytes: int, max_items: int = 1024):
        if not math.isfinite(seconds) or seconds <= 0 or max_bytes <= 0 or max_items <= 0:
            raise ValueError('Invalid buffer capacity')
        self.seconds, self.max_bytes, self.max_items = seconds, max_bytes, max_items
        self._items: deque[Sample] = deque()
        self.bytes_used = 0
        self._last = -math.inf

    def expire(self, now: float):
        if not math.isfinite(now) or now < self._last:
            raise ValueError('Time must be finite and monotonic')
        self._last = now
        while self._items and self._items[0].time < now - self.seconds:
            self._remove()

    def _remove(self):
        self.bytes_used -= len(self._items.popleft().data)

    def append(self, now: float, data: bytes) -> bool:
        self.expire(now)
        if not isinstance(data, bytes):
            raise TypeError('Expected immutable bytes')
        if len(data) > self.max_bytes:
            return False
        while self._items and (self.bytes_used + len(data) > self.max_bytes or len(self._items) >= self.max_items):
            self._remove()
        self._items.append(Sample(now, data))
        self.bytes_used += len(data)
        return True

    def __len__(self):
        return len(self._items)
