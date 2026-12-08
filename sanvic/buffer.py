from collections import deque
from dataclasses import dataclass
import math

from .cadence import _finite_number

@dataclass(frozen=True, slots=True)
class Sample:
    time: float
    data: bytes

class RingBuffer:
    """Single-threaded FIFO; payload bounded by age, bytes and item count."""
    def __init__(self, seconds: float, max_bytes: int, max_items: int = 1024):
        if (not _finite_number(seconds) or seconds <= 0
                or type(max_bytes) is not int or max_bytes <= 0
                or type(max_items) is not int or max_items <= 0):
            raise ValueError('Invalid buffer capacity')
        self.seconds, self.max_bytes, self.max_items = seconds, max_bytes, max_items
        self._items: deque[Sample] = deque()
        self.bytes_used = 0
        self._last = -math.inf

    def expire(self, now: float) -> None:
        if not _finite_number(now) or now < 0 or now < self._last:
            raise ValueError('Time must be finite and monotonic')
        self._last = now
        while self._items and self._items[0].time < now - self.seconds:
            self._remove()

    def _remove(self) -> None:
        self.bytes_used -= len(self._items.popleft().data)

    def append(self, now: float, data: bytes) -> bool:
        if not isinstance(data, bytes):
            raise TypeError('Expected immutable bytes')
        self.expire(now)
        if len(data) > self.max_bytes:
            return False
        while self._items and (self.bytes_used + len(data) > self.max_bytes or len(self._items) >= self.max_items):
            self._remove()
        self._items.append(Sample(now, data))
        self.bytes_used += len(data)
        return True

    def __len__(self) -> int:
        return len(self._items)
