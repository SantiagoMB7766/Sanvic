"""Local video sources with explicit ownership of capture resources."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import math
from pathlib import Path
import time

import cv2
import numpy as np

from .synthetic import OBJECT_SCENES, frame_limit, frames, object_scene_frames, stop_sign_frames


FrameStream = Iterator[tuple[float, np.ndarray]]


@dataclass(frozen=True, slots=True)
class VideoSource:
    kind: str
    frames: FrameStream


def _capture_frames(cap: cv2.VideoCapture, live: bool, seconds: float) -> FrameStream:
    fps = cap.get(cv2.CAP_PROP_FPS)
    fps = fps if math.isfinite(fps) and fps > 0 else 25.0
    start = time.monotonic()
    index = 0
    while True:
        timestamp = time.monotonic() - start if live else index / fps
        if timestamp >= seconds:
            return
        ok, frame = cap.read()
        if not ok:
            return
        if live:
            timestamp = time.monotonic() - start
            if timestamp >= seconds:
                return
        yield timestamp, frame
        index += 1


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
        yield VideoSource(
            "webcam" if live else "local_file", _capture_frames(cap, live, seconds)
        )
    finally:
        cap.release()
