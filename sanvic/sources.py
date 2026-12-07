"""Local video sources with explicit ownership of capture resources."""

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import math
from pathlib import Path
import time

import cv2
import numpy as np

from .images import bgr_frame_size
from .synthetic import (
    OBJECT_SCENES,
    frame_limit,
    frames,
    object_scene_frames,
    stop_sign_frames,
)


FrameStream = Iterator[tuple[float, np.ndarray]]


@dataclass(frozen=True, slots=True)
class VideoSource:
    kind: str
    frames: FrameStream
    diagnostics: "CaptureDiagnostics | None" = None


@dataclass(slots=True)
class CaptureDiagnostics:
    backend: str | None = None
    reported_fps: float | None = None
    declared_frames: int | None = None
    decoded_frames: int = 0
    backend_timestamp_frames: int = 0
    estimated_timestamp_frames: int = 0
    read_calls: int = 0
    read_wall_seconds: float = 0.0
    max_read_wall_seconds: float = 0.0
    termination: str = "consumer_stopped"


def _property(cap: cv2.VideoCapture, key: int) -> float | None:
    try:
        value = cap.get(key)
    except cv2.error:
        return None
    return value if math.isfinite(value) else None


def _capture_frames(
    cap: cv2.VideoCapture, live: bool, seconds: float, diagnostics: CaptureDiagnostics
) -> Generator[tuple[float, np.ndarray], None, None]:
    fps = diagnostics.reported_fps or 25.0
    start = time.monotonic()
    origin_ms = None
    last_timestamp = -math.inf
    while True:
        if live and time.monotonic() - start >= seconds:
            diagnostics.termination = "duration_limit"
            return
        read_start = time.perf_counter()
        try:
            ok, frame = cap.read()
        except cv2.error:
            diagnostics.termination = "read_failed"
            raise RuntimeError("Video backend raised an error decoding a frame") from None
        finally:
            elapsed = time.perf_counter() - read_start
            diagnostics.read_calls += 1
            diagnostics.read_wall_seconds += elapsed
            diagnostics.max_read_wall_seconds = max(
                diagnostics.max_read_wall_seconds, elapsed
            )
        if not ok:
            count = diagnostics.decoded_frames
            if live or not count:
                diagnostics.termination = "read_failed"
                raise RuntimeError(f"Video capture read failed after {count} decoded frames")
            declared = diagnostics.declared_frames
            if declared is not None and count < declared:
                diagnostics.termination = "possible_truncation"
            elif count == declared:
                diagnostics.termination = "likely_eof"
            else:
                diagnostics.termination = "eof_or_decode_failure"
            return
        try:
            bgr_frame_size(frame)
        except ValueError:
            diagnostics.termination = "read_failed"
            raise RuntimeError("Video backend returned an invalid decoded frame") from None

        index = diagnostics.decoded_frames
        diagnostics.decoded_frames += 1
        from_backend = False
        if live:
            timestamp = time.monotonic() - start
        else:
            # POS_MSEC can follow VFR but is backend-dependent, not a raw PTS API.
            nominal = index / fps
            position = _property(cap, cv2.CAP_PROP_POS_MSEC)
            timestamp = (
                nominal if nominal > last_timestamp else last_timestamp + 1 / fps
            )
            if position is not None and position >= 0:
                if origin_ms is None:
                    origin_ms = position - 1000 * nominal
                relative = (position - origin_ms) / 1000
                if math.isfinite(relative) and relative > last_timestamp:
                    timestamp = relative
                    from_backend = True
        if timestamp >= seconds:
            diagnostics.termination = "duration_limit"
            return
        if not live:
            diagnostics.backend_timestamp_frames += int(from_backend)
            diagnostics.estimated_timestamp_frames += int(not from_backend)
        last_timestamp = timestamp
        yield timestamp, frame
        # Drop the adapter's reference before the next synchronous read.
        del frame


def validate_source(source: str, seconds: float) -> None:
    """Preflight configuration without opening a device or decoding video.

    open_source repeats this check: preflight cannot reserve a local input file.
    """
    try:
        valid = not isinstance(seconds, bool) and math.isfinite(seconds) and seconds > 0
    except (TypeError, OverflowError):
        valid = False
    if not valid:
        raise ValueError("--seconds must be positive and finite")
    objects = source in {f"synthetic_object_{scene}" for scene in OBJECT_SCENES}
    if source in ("synthetic", "synthetic_stop_sign") or objects:
        frame_limit(seconds)
        if objects and seconds > 120:
            raise ValueError("Synthetic object duration must be in (0,120]")
    elif source != "webcam" and not Path(source).is_file():
        raise ValueError("Only existing local video files are supported in this prototype")


@contextmanager
def open_source(source: str, seconds: float) -> Iterator[VideoSource]:
    """Open a bounded local source; release the capture even on failure."""
    validate_source(source, seconds)
    if source in ("synthetic", "synthetic_stop_sign"):
        generate = frames if source == "synthetic" else stop_sign_frames
        yield VideoSource(source, generate(seconds))
        return
    if source in {f"synthetic_object_{scene}" for scene in OBJECT_SCENES}:
        yield VideoSource(
            source,
            object_scene_frames(source.removeprefix("synthetic_object_"), seconds),
        )
        return
    live = source == "webcam"
    cap = cv2.VideoCapture(0 if live else str(Path(source)))
    try:
        if not cap.isOpened():
            raise RuntimeError("Cannot open source; check permissions or video format")
        diagnostics = CaptureDiagnostics()
        try:
            diagnostics.backend = cap.getBackendName()
        except cv2.error:
            pass
        if not live:
            fps = _property(cap, cv2.CAP_PROP_FPS)
            # Reject unusable estimates while accepting very slow files.
            if fps is not None and 1e-6 <= fps <= 1e6:
                diagnostics.reported_fps = fps
            count = _property(cap, cv2.CAP_PROP_FRAME_COUNT)
            if count is not None and 1 <= count < 2**53 and count == int(count):
                diagnostics.declared_frames = int(count)
        stream = _capture_frames(cap, live, seconds, diagnostics)
        try:
            yield VideoSource("webcam" if live else "local_file", stream, diagnostics)
        finally:
            stream.close()
    finally:
        cap.release()
