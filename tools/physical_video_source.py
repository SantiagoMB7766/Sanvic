"""One-pass local FFmpeg source preparation; never authorizes a physical scene."""

from collections.abc import Callable
from fractions import Fraction
from math import ceil, isfinite
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from typing import TypeVar

import cv2
import numpy as np


MAX_NS = 2**63 - 1
MAX_FRAME_BYTES = 2_764_800
_STAGES = ('construct', 'open', 'is_opened', 'backend', 'read', 'position',
           'release', 'closed_check')
_T = TypeVar('_T')


def _distribution(values: list[int]) -> dict:
    ordered = sorted(values)
    n = len(ordered)
    return dict(total=sum(ordered), max=ordered[-1] if n else None,
                **{f'p{p}': ordered[ceil(p*n/100)-1] if n >= minimum else None
                   for p, minimum in ((50, 2), (95, 20), (99, 100))})


class PhysicalVideoSource:
    """Consume an approved local file with exact caller-supplied PTS and shape.

    Use a context manager; never reopen or retain frames. A failed terminal
    read after the full schedule is not certified decoder EOF. The source
    cannot authenticate a file, an approved scene, calibration or continuity.
    No output is a physical event or a full producer budget measurement.
    """

    def __init__(self, path: Path, expected_ns: tuple[int, ...],
                 frame_shape: tuple[int, int, int]) -> None:
        if (not isinstance(path, Path) or path.anchor.startswith('\\\\')
                or type(expected_ns) is not tuple or not 1 <= len(expected_ns) <= 256
                or any(type(v) is not int or not 0 <= v <= MAX_NS for v in expected_ns)
                or expected_ns[0] != 0
                or any(b <= a for a, b in zip(expected_ns, expected_ns[1:]))
                or type(frame_shape) is not tuple or len(frame_shape) != 3
                or any(type(v) is not int for v in frame_shape)
                or min(frame_shape[:2]) < 3 or frame_shape[2] != 3
                or frame_shape[0]*frame_shape[1]*3 > MAX_FRAME_BYTES):
            raise ValueError('Invalid local video source profile')
        self._path, self._expected, self._shape = path, expected_ns, frame_shape
        self._cap = None
        self._started = self._closed = self._release_attempted = False
        self._terminal_read_failed = False
        self._decoded = self._yielded = 0
        self._max_frame_bytes = 0
        self._failure: str | None = None
        self._times = {name: ([], []) for name in _STAGES}

    def _time(self, name: str, action: Callable[[], _T]) -> _T:
        wall, cpu = perf_counter_ns(), process_time_ns()
        try:
            return action()
        finally:
            w, c = self._times[name]
            w.append(perf_counter_ns()-wall)
            c.append(process_time_ns()-cpu)

    def __enter__(self):
        if self._started:
            raise RuntimeError('Source cannot reopen')
        self._started = True
        try:
            if not self._path.is_file():
                raise ValueError('Expected existing local video file')
            self._cap = self._time('construct', cv2.VideoCapture)
            opened = self._time('open', lambda: self._cap.open(str(self._path), cv2.CAP_FFMPEG))
            if not opened or not self._time('is_opened', self._cap.isOpened):
                raise ValueError('FFmpeg source did not open')
            if self._time('backend', self._cap.getBackendName) != 'FFMPEG':
                raise ValueError('Unexpected video backend')
        except BaseException as error:
            self._failure = 'open_failed'
            self._close_after(error)
            raise
        return self

    def _close_after(self, primary: BaseException | None) -> None:
        try:
            self.close()
        except Exception as cleanup:
            # A regular cleanup error must not turn a user interruption
            # into an ordinary source failure swallowed by the replay.
            if isinstance(primary, (KeyboardInterrupt, SystemExit)):
                raise primary from cleanup
            raise

    def __exit__(self, exc_type, exc, tb):
        self._close_after(exc)
        return False

    def __iter__(self):
        return self

    def __next__(self) -> tuple[int, np.ndarray]:
        if not self._started:
            raise RuntimeError('Enter source context before reading')
        if self._cap is None:
            if self._closed and self._terminal_read_failed and self._failure is None:
                raise StopIteration
            raise RuntimeError('Source is not readable')
        try:
            ok, frame = self._time('read', self._cap.read)
            if not ok:
                if frame is not None or self._yielded != len(self._expected):
                    self._failure = 'short_or_invalid_read'
                    raise ValueError('Incomplete video source')
                self._terminal_read_failed = True
                self.close()
            else:
                self._decoded += 1
                if self._yielded == len(self._expected):
                    self._failure = 'unexpected_tail'
                    raise ValueError('Unexpected video tail')
                if (type(frame) is not np.ndarray or frame.dtype != np.uint8
                        or frame.shape != self._shape):
                    self._failure = 'frame_profile'
                    raise ValueError('Unexpected frame profile')
                self._max_frame_bytes = max(self._max_frame_bytes, frame.nbytes)
                pts = float(self._time('position', lambda: self._cap.get(cv2.CAP_PROP_POS_MSEC)))
                if not isfinite(pts) or pts < 0:
                    self._failure = 'invalid_position'
                    raise ValueError('Invalid reported video position')
                timestamp = round(Fraction(*pts.as_integer_ratio())*1_000_000)
                if timestamp != self._expected[self._yielded]:
                    self._failure = 'position_mismatch'
                    raise ValueError('Unexpected video position')
                self._yielded += 1
                return timestamp, frame
        except BaseException as error:
            if self._failure is None:
                self._failure = 'read_failed'
            self._close_after(error)
            raise
        raise StopIteration

    def close(self) -> None:
        """Attempt release once; a native failure remains visible, never success."""
        cap, self._cap = self._cap, None
        if cap is None:
            return
        self._release_attempted = True
        try:
            self._time('release', cap.release)
            if self._time('closed_check', cap.isOpened):
                raise RuntimeError('Video capture remains open')
            self._closed = True
        except BaseException:
            self._failure = 'close_failed'
            raise

    def report(self) -> dict:
        return dict(expected_frames=len(self._expected), decoded_frames=self._decoded,
                    yielded_frames=self._yielded,
                    omitted_frames=len(self._expected)-self._yielded,
                    max_frame_bytes=self._max_frame_bytes,
                    terminal_read_failed=self._terminal_read_failed,
                    release_attempted=self._release_attempted, source_closed=self._closed,
                    schedule_complete=(self._failure is None and self._closed
                                       and self._terminal_read_failed
                                       and self._yielded == len(self._expected)),
                    failure=self._failure, decoder_eof_certified=False,
                    physical_budget_validated=False,
                    stages={name: dict(calls=len(w), wall_ns=_distribution(w),
                                       cpu_ns=_distribution(c))
                            for name, (w, c) in self._times.items()})
