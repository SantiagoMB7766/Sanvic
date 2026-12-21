"""Bounded scheduling for the dedicated Core ML archive custodian."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from typing import Callable, Generator, Iterator

import cv2
import numpy as np

from sanvic.detection import Detection, ObjectDetector
from sanvic.temporal import ObservationRef

_Row = tuple[ObservationRef, np.ndarray]


def _configure() -> None:
    # OpenCL selection is thread-local. Never change global thread counts here.
    cv2.ocl.setUseOpenCL(False)
    if cv2.ocl.useOpenCL() or cv2.getNumThreads() != 1:
        raise RuntimeError("Unexpected archive worker profile")


class _Current:
    """Single-consumer rendezvous with the guarded call for this exact array."""

    def __init__(self) -> None:
        self.pending: tuple[np.ndarray, Future[tuple[Detection, ...]]] | None = None

    def detect(self, frame: np.ndarray) -> tuple[Detection, ...]:
        if self.pending is None or self.pending[0] is not frame:
            raise ValueError("Unexpected archive inference input")
        _, result = self.pending
        self.pending = None
        return result.result()


@contextmanager
def overlap_archive(
    source: Generator[_Row, None, None], detector: ObjectDetector, *,
    permitted: Callable[[], bool], expected_ns: tuple[int, ...], clip: str,
    grid: tuple[int, int],
) -> Iterator[tuple[Iterator[_Row], _Current]]:
    """Overlap one read and one inference with the synchronous baseline.

    The private decoder owns its context on one thread. Never infer i+1
    until both arms and the observer have consumed i. Join before unload.
    """
    current = _Current()

    def read() -> _Row | None:
        if permitted() is not True:
            raise PermissionError("Archive read withdrawn")
        return next(source, None)

    def rows() -> Iterator[_Row]:
        ahead = reader.submit(read)
        for i, ns in enumerate(expected_ns):
            row = ahead.result()
            if row is None:
                raise ValueError("Incomplete archive")
            ref, frame = row
            if (type(ref) is not ObservationRef or ref.session_id != clip
                    or ref.frame_index != i or ref.timestamp_ns != ns
                    or type(frame) is not np.ndarray or frame.dtype != np.uint8
                    or frame.shape != (*grid[::-1], 3) or not frame.flags.owndata):
                raise ValueError("Invalid archive input")
            frame.setflags(write=False)
            current.pending = frame, worker.submit(detector.detect, frame)
            ahead = reader.submit(read)
            yield row
            if current.pending is not None:
                raise ValueError("Unconsumed archive inference")
        if ahead.result() is not None:
            raise ValueError("Unexpected trailing frame")

    with (ThreadPoolExecutor(1, "archive-reader", initializer=_configure) as reader,
          ThreadPoolExecutor(1, "archive-infer", initializer=_configure) as worker):
        iterator = rows()
        try:
            yield iterator, current
        finally:
            iterator.close()
            # FIFO after any pending read, also on early exit or revocation.
            reader.submit(source.close).result()
