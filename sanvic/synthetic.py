import numpy as np
import cv2
import math


def stop_sign_frame() -> np.ndarray:
    """Deterministic drawn object demo; not a photograph or an accuracy dataset."""
    image = np.full((640, 640, 3), 235, dtype=np.uint8)
    cv2.rectangle(image, (308, 350), (330, 635), (100, 100, 100), -1)
    points = np.array(
        [
            (
                int(320 + 180 * math.cos(math.pi / 8 + i * math.pi / 4)),
                int(280 + 180 * math.sin(math.pi / 8 + i * math.pi / 4)),
            )
            for i in range(8)
        ],
        dtype=np.int32,
    )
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
    image = stop_sign_frame()
    for index in range(math.ceil(seconds * fps)):
        timestamp = index / fps
        if timestamp >= seconds:
            return
        yield timestamp, image.copy()


def frames(seconds: float, fps: int = 25):
    """Deterministic scene: static / moving rectangle / static. No people."""
    for i in range(round(seconds * fps)):
        t = i / fps
        image = np.zeros((360, 640, 3), dtype=np.uint8)
        phase = t % 12
        x = 20 if phase < 4 else (20 + int((phase - 4) * 100) if phase < 8 else 420)
        cv2.rectangle(image, (x, 100), (x + 80, 230), (210, 210, 210), -1)
        yield t, image
