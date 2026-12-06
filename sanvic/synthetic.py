import numpy as np
import cv2
import math
from collections.abc import Iterator

from .object_evaluation import Box, ObjectBox


OBJECT_SCENES = ("background", "brief", "moving", "static")
OBJECT_FPS = 25
OBJECT_SECONDS = 2
OBJECT_FRAMES = OBJECT_FPS * OBJECT_SECONDS


def frame_limit(seconds: float, fps: int = 25) -> int:
    """Validate duration/rate and compute a finite synthetic loop bound.

    An exact rational ceiling avoids losing the last frame when seconds*fps
    rounds down to an integer. Generated float timestamps still check the endpoint.
    """
    try:
        if (isinstance(seconds, bool) or not math.isfinite(seconds) or seconds <= 0
                or type(fps) is not int or fps <= 0):
            raise ValueError("Invalid synthetic duration or frame rate")
        if not math.isfinite(seconds * fps):
            raise ValueError("Synthetic duration/rate exceeds finite numeric range")
        numerator, denominator = seconds.as_integer_ratio()
        return (numerator * fps + denominator - 1) // denominator
    except (OverflowError, TypeError, AttributeError) as exc:
        raise ValueError("Synthetic duration/rate exceeds finite numeric range") from exc


def _stop_points() -> np.ndarray:
    return np.array(
        [
            (
                int(320 + 180 * math.cos(math.pi / 8 + i * math.pi / 4)),
                int(280 + 180 * math.sin(math.pi / 8 + i * math.pi / 4)),
            )
            for i in range(8)
        ],
        dtype=np.int32,
    )


def stop_sign_frame() -> np.ndarray:
    """Deterministic drawn object demo; not a photograph or an accuracy dataset."""
    image = np.full((640, 640, 3), 235, dtype=np.uint8)
    cv2.rectangle(image, (308, 350), (330, 635), (100, 100, 100), -1)
    points = _stop_points()
    cv2.fillPoly(image, [points], (0, 0, 205))
    cv2.polylines(image, [points], True, (255, 255, 255), 10)
    cv2.putText(
        image,
        "STOP",
        (191, 309),
        cv2.FONT_HERSHEY_SIMPLEX,
        2.1,
        (255, 255, 255),
        8,
        cv2.LINE_AA,
    )
    return image


def stop_sign_frames(seconds: float, fps: int = 25):
    count = frame_limit(seconds, fps)
    image = stop_sign_frame()
    for index in range(count):
        timestamp = index / fps
        if timestamp >= seconds:
            return
        yield timestamp, image.copy()


def frames(seconds: float, fps: int = 25):
    """Deterministic scene: static / moving rectangle / static. No people."""
    for i in range(frame_limit(seconds, fps)):
        t = i / fps
        if t >= seconds:
            return
        image = np.zeros((360, 640, 3), dtype=np.uint8)
        phase = t % 12
        x = 20 if phase < 4 else (20 + int((phase - 4) * 100) if phase < 8 else 420)
        cv2.rectangle(image, (x, 100), (x + 80, 230), (210, 210, 210), -1)
        yield t, image


def _object_layout(scene: str, index: int) -> tuple[bool, int]:
    if scene not in OBJECT_SCENES or type(index) is not int or index < 0:
        raise ValueError("Invalid synthetic scene or frame index")
    phase = index % OBJECT_FRAMES
    visible = scene != "background" and (scene != "brief" or 18 <= phase < 23)
    shift = (
        round(64 * math.sin(2 * math.pi * phase / OBJECT_FRAMES))
        if scene == "moving"
        else 0
    )
    return visible, shift


def object_scene_reference(scene: str, index: int) -> tuple[ObjectBox, ...]:
    """Geometry of the drawn face, including its 10-pixel outline, not the pole.

    Inclusive raster bounds become half-open xyxy with +1 on the upper edge.
    These labels depend only on the renderer geometry, never detector output.
    """
    visible, shift = _object_layout(scene, index)
    if not visible:
        return ()
    points = _stop_points()
    low, high = points.min(axis=0) - 5, points.max(axis=0) + 6
    return (
        ObjectBox(
            11,
            Box(
                (int(low[0]) + shift) / 640,
                int(low[1]) / 640,
                (int(high[0]) + shift) / 640,
                int(high[1]) / 640,
            ),
        ),
    )


def object_scene_frames(
    scene: str, seconds: float = OBJECT_SECONDS
) -> Iterator[tuple[float, np.ndarray]]:
    """Deterministic object fixtures; four variants of one correlated drawing."""
    _object_layout(scene, 0)
    count = frame_limit(seconds, OBJECT_FPS)
    if not math.isfinite(seconds) or not 0 < seconds <= 120:
        raise ValueError("Synthetic object duration must be in (0,120]")
    drawn = stop_sign_frame()
    background = np.full_like(drawn, 235)
    for index in range(count):
        timestamp = index / OBJECT_FPS
        if timestamp >= seconds:
            return
        visible, shift = _object_layout(scene, index)
        if not visible:
            image = background.copy()
        elif shift:
            image = cv2.warpAffine(
                drawn,
                np.float32([[1, 0, shift], [0, 1, 0]]),
                (640, 640),
                borderValue=(235, 235, 235),
            )
        else:
            image = drawn.copy()
        yield timestamp, image
