"""Opt-in #322 tabletop transport for Studio. No media or decoder authority."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Event
from time import monotonic_ns
from typing import Callable

import numpy as np

from tools import generated_stream as source
from tools import studio_scene
from tools.mvp16_media import SHAPE, map_digest

PROFILE = "tabletop-bgr-r1"
COUNT = source.CYCLE
STEP = source.STEP_NS
# A recipe identity, not a purported hash of pixels that have yet to arrive.
IDENTITY = sha256(PROFILE.encode() + np.__version__.encode() + b"".join(
    sha256(Path(path).read_bytes()).digest()
    for path in (source.__file__, studio_scene.__file__, __file__)
)).hexdigest()


def mapping(first: int) -> dict:
    if type(first) is not int or first not in range(0, COUNT, 256):
        raise ValueError("Invalid tabletop boundary")
    return dict(original=IDENTITY, profile=PROFILE, first=first,
                pts=[str(i * STEP) for i in range(first, min(first + 256, COUNT))])


def verified(part: dict, pos: int) -> bool:
    """Keep the proof of generated EOF distinct from a PyAV decoder receipt."""
    plan = mapping(pos)
    receipt = part.get("transport")
    n = len(plan["pts"])
    return (part.get("map") == plan and part.get("clocks") == [[i, 1, 25] for i in range(n)]
            and isinstance(receipt, dict) and set(receipt) == {"protocol", "map", "pixels", "frames"}
            and receipt["protocol"] == PROFILE and receipt["map"] == map_digest(plan).hex()
            and type(receipt["frames"]) is int and receipt["frames"] == n
            and isinstance(receipt["pixels"], str) and len(receipt["pixels"]) == 64
            and all(c in "0123456789abcdef" for c in receipt["pixels"]))


class Table:
    """One pull cursor per attempt. Resume only by skipping a committed prefix."""

    def __init__(self, report: Callable[[dict], None] | None = None):
        self.report = report  # None only for unpaced playback, never for analysis.
        self.stop = Event()
        self.cursor = None
        self.previous = None
        self.last_report = None

    @contextmanager
    def open(self, count: int):
        if count != COUNT or self.stop.is_set():
            raise ValueError("Expected one fresh tabletop cycle")
        try:
            yield None, ((mapping(i), Segment(self, i)) for i in range(0, COUNT, 256))
        finally:
            self.stop.set()
            if self.cursor is not None:
                self.cursor.close()

    def pull(self, index):
        if self.cursor is None:
            self.cursor = (source.samples(COUNT, self.stop, first=index) if self.report
                           else source.drawings(COUNT, index))
        item = next(self.cursor, None)
        if item is None:
            raise ValueError("Early tabletop EOF")
        if not self.report:
            actual, pixels = item
            if actual != index:
                raise ValueError("Reconstruction gap")
            return pixels, None
        if (item.index != index or item.pts_ns != index * STEP or item.segment != index // 256
                or item.start is not (index % 256 == 0) or type(item.captured_ns) is not int
                or (self.previous is not None and item.captured_ns - self.previous < STEP)):
            raise ValueError("Tabletop discontinuity or catch-up burst")
        self.previous = item.captured_ns
        return item.bgr, item.captured_ns


class Segment:
    def __init__(self, table: Table, first: int):
        self.table, self.first = table, first
        self.size = min(256, COUNT - first)
        self.receipt = None
        self.iterator = self._consume()
        self.metrics = None

    def __iter__(self):
        return self.iterator

    def _consume(self):
        from tools.studio_local import jpeg

        digest = sha256()
        latencies = []
        table = self.table
        for i in range(self.size):
            index = self.first + i
            image, captured = table.pull(index)
            if image.shape != SHAPE or image.dtype != np.uint8 or not image.flags.c_contiguous:
                raise ValueError("Unexpected BGR format")
            digest.update(image)
            yield (i, 1, 25), image
            if table.report:
                if not i:
                    start = captured
                done = monotonic_ns()
                if done < captured:
                    raise ValueError("Processing clock regressed")
                latencies.append(done - captured)
                if (table.last_report is None or done - table.last_report >= 250_000_000
                        or i + 1 == self.size):
                    table.last_report = done
                    metrics = dict(index=index, first=self.first, pts=str(index * STEP),
                                   inputFps=i * 1e9 / (captured-start) if i else None,
                                   processedFps=(i+1) * 1e9 / (done-start) if done > start else None,
                                   serviceMs=latencies[-1] / 1e6)
                    table.report(dict(**metrics, jpeg=jpeg(image)))
        if self.first + self.size == COUNT and next(table.cursor, None) is not None:
            raise ValueError("Trailing tabletop frame")
        if table.report:
            ordered = sorted(latencies)
            self.metrics = dict(metrics, p50Ms=ordered[(self.size-1)//2]/1e6,
                                p95Ms=ordered[(95*self.size-1)//100]/1e6,
                                elapsedNs=done-start)
        self.receipt = dict(protocol=PROFILE, map=map_digest(mapping(self.first)).hex(),
                            frames=self.size, pixels=digest.hexdigest())

    def finish(self) -> dict:
        if next(self.iterator, None) is not None or not self.receipt:
            raise ValueError("Incomplete tabletop consumption")
        return self.receipt
