"""Progressive tabletop for local experiments. No device, file or network input."""

from dataclasses import dataclass
from threading import Event
from time import monotonic_ns
from typing import Callable, Iterator

import numpy as np

from tools.studio_scene import tabletop

STEP_NS = 40_000_000
CYCLE = 600


@dataclass(frozen=True)
class Sample:
    index: int
    pts_ns: int
    segment: int
    start: bool
    captured_ns: int
    bgr: np.ndarray


@dataclass
class Stats:
    generated: int = 0
    delivered: int = 0
    segments: int = 0
    slow_callbacks: int = 0
    max_callback_ns: int = 0
    max_interval_ns: int = 0
    min_interval_ns: int | None = None
    status: str = "ready"


def drawings(count: int, first: int = 0) -> Iterator[tuple[int, np.ndarray]]:
    """Unpaced deterministic pixels for capture and exact local reconstruction."""
    if (type(count) is not int or type(first) is not int or not 0 <= first < count <= 4352):
        raise ValueError("Invalid generated frame budget")
    texture = np.random.default_rng(42).integers(0, 256, (40, 40, 3), dtype=np.uint8)
    for index in range(first, count):
        yield index, tabletop(index % CYCLE, texture)


def samples(count: int, stop: Event, *, clock: Callable[[], int] = monotonic_ns,
            first: int = 0) -> Iterator[Sample]:
    """Pull one frame at a time. Only this generated source may slow its delivery."""
    last = None
    for index, pixels in drawings(count, first):
        if stop.is_set():
            return
        cycle, offset = divmod(index, CYCLE)
        local, within = divmod(offset, 256)
        now = clock()
        if last is not None:
            while now < last + STEP_NS:
                if now < last:
                    raise ValueError("Monotonic clock regressed")
                if stop.wait((last + STEP_NS - now) / 1e9):
                    return
                now = clock()
        if stop.is_set():
            return
        last = now
        yield Sample(index, index * STEP_NS, cycle * 3 + local, within == 0, now, pixels)
        del pixels


def stream(count: int, consume: Callable[[Sample], None], stop: Event,
           *, clock: Callable[[], int] = monotonic_ns, stats: Stats | None = None) -> Stats:
    """Synchronous handoff: do not generate the next image until the callback returns."""
    result = stats if stats is not None else Stats()
    if result != Stats():
        raise ValueError("Use fresh counters for each attempt")
    result.status = "running"
    previous = None
    try:
        for sample in samples(count, stop, clock=clock):
            result.generated += 1
            if (result.delivered >= count or sample.index != result.delivered
                    or sample.pts_ns != result.delivered * STEP_NS):
                raise ValueError("Discontinuous generated clock")
            if previous is not None:
                gap = sample.captured_ns - previous
                if gap < STEP_NS:
                    raise ValueError("Catch-up burst")
                result.min_interval_ns = min(result.min_interval_ns or gap, gap)
                result.max_interval_ns = max(result.max_interval_ns, gap)
            previous = sample.captured_ns
            result.segments += int(sample.start)
            consume(sample)
            result.delivered += 1
            elapsed = clock() - previous
            if elapsed < 0:
                raise ValueError("Monotonic clock regressed")
            result.max_callback_ns = max(result.max_callback_ns, elapsed)
            result.slow_callbacks += int(elapsed > STEP_NS)
            del sample
        if result.delivered == count:
            result.status = "finished"
        elif stop.is_set():
            result.status = "cancelled"
        else:
            raise ValueError("Missing generated frames")
        return result
    finally:
        if result.status == "running":
            result.status = "failed"


if __name__ == "__main__":
    import argparse
    from dataclasses import asdict
    import json
    import signal

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.frames <= 4352:
        parser.error("Use 1–4352 generated frames")
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    started = monotonic_ns()
    result = stream(args.frames, lambda _: None, stop)
    print(json.dumps(dict(**asdict(result), wall_ns=monotonic_ns()-started)))
