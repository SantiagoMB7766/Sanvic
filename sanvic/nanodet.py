"""Verified OpenCV Zoo NanoDet FP32 adapter, CPU only, no runtime downloads.

Contract reference: OpenCV Zoo nanodet.py/demo.py at 48b10fa (Apache-2.0),
OpenCV / GSoC 2022, Sri Siddarth Chakaravarthy; upstream NanoDet by RangiLyu.
Sanvic changes: bounded canvas, strict export/shape validation, stable softmax,
global top-k before geometry and class-aware NMS. See THIRD_PARTY_NOTICES.md.
"""

from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
import time

import cv2
import numpy as np

from .detection import (
    COCO_LABELS,
    Detection,
    DetectionSettings,
    _nms,
    _stable_top_k,
    _verified_model_bytes,
)
from .images import bgr_frame_size


MODEL_ID = "opencv-zoo-nanodet-2022nov-fp32"
MODEL_SIZE_BYTES = 3_800_954
MODEL_SHA256 = "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186"
INPUT_SIZE = 416
STRIDES = (8, 16, 32)
OUTPUT_NAMES = ("792", "795", "814", "817", "836", "839")
MEAN = (103.53, 116.28, 123.675)
STD = (57.375, 57.12, 58.395)


def prepare_input(frame: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Centered black letterbox, RGB, then the exact upstream mean/std vectors.

    Transform is (top, left, resized_height, resized_width). Integer sizing
    preserves the dominant axis; only the 416 canvas becomes float32.
    """
    height, width = bgr_frame_size(frame)
    if width >= height:
        rw, rh = INPUT_SIZE, max(1, height * INPUT_SIZE // width)
    else:
        rh, rw = INPUT_SIZE, max(1, width * INPUT_SIZE // height)
    top, left = (INPUT_SIZE - rh) // 2, (INPUT_SIZE - rw) // 2
    if height == width == INPUT_SIZE:
        canvas = frame
    else:
        canvas = np.zeros((INPUT_SIZE, INPUT_SIZE, 3), dtype=np.uint8)
        roi = canvas[top : top + rh, left : left + rw]
        if (rw, rh) == (width, height):
            roi[:] = frame
        else:
            resized = cv2.resize(
                frame, (rw, rh), dst=roi, interpolation=cv2.INTER_AREA
            )
            if resized is not roi:
                roi[:] = resized
    blob = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    blob -= np.asarray(MEAN, dtype=np.float32).reshape(1, 3, 1, 1)
    blob /= np.asarray(STD, dtype=np.float32).reshape(1, 3, 1, 1)
    return blob, (top, left, rh, rw)


@lru_cache(maxsize=1)
def _anchors() -> tuple[np.ndarray, np.ndarray]:
    points, expanded = [], []
    for stride in STRIDES:
        side = INPUT_SIZE // stride
        x, y = np.meshgrid(np.arange(side), np.arange(side))
        points.append(
            np.column_stack((x.ravel(), y.ravel())) * stride + (stride - 1) / 2
        )
        expanded.append(np.full(side * side, stride))
    anchors = np.concatenate(points).astype(np.float64)
    strides = np.concatenate(expanded).astype(np.float64)
    anchors.setflags(write=False)
    strides.setflags(write=False)
    return anchors, strides


def _select_candidates(
    classes: list[np.ndarray], logits: list[np.ndarray], threshold: float, top_k: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Rank across levels without concatenating the full class/logit tensors."""
    level_labels = [np.argmax(cls, axis=1) for cls in classes]
    labels = np.concatenate(level_labels)
    # Concatenating only maxima retains NumPy's common score dtype before
    # comparing the threshold. Stable ties still follow global row order.
    scores = np.concatenate([
        cls[np.arange(len(cls)), lab] for cls, lab in zip(classes, level_labels)
    ])
    candidates = np.flatnonzero(scores >= threshold)
    candidates = _stable_top_k(scores, candidates, top_k)
    selected = np.empty((len(candidates), 32), dtype=np.float64)
    offset = 0
    for level in logits:
        end = offset + len(level)
        mask = (candidates >= offset) & (candidates < end)
        # Scatter into globally ranked order, not level order.
        selected[mask] = level[candidates[mask] - offset]
        offset = end
    return candidates, labels[candidates], scores[candidates], selected


def _distribution_distances(selected: np.ndarray) -> np.ndarray:
    """Reuse the private, owned float64 logit buffer for stable softmax."""
    selected -= selected.max(axis=2, keepdims=True)
    np.exp(selected, out=selected)
    selected /= selected.sum(axis=2, keepdims=True)
    return selected @ np.arange(8, dtype=np.float64)


def decode_output(
    outputs: tuple[np.ndarray, ...] | list[np.ndarray],
    frame_size: tuple[int, int],
    transform: tuple[int, int, int, int],
    settings: DetectionSettings,
) -> tuple[Detection, ...]:
    """Decode the six fixed tensors; no input/output buffers are modified.

    DFL logits describe four distributions over 0..7 at strides 8/16/32.
    This exact export has three levels, despite a fourth stride in the example's
    unused anchor list. Class scores are direct probabilities, no objectness.
    """
    if not isinstance(outputs, (tuple, list)) or len(outputs) != 6:
        raise ValueError("Expected the six NanoDet FP32 output tensors")
    h, w = frame_size
    if (
        type(h) is not int
        or type(w) is not int
        or not 1 <= min(h, w)
        or max(h, w) >= 2**31
        or len(transform) != 4
        or any(type(v) is not int for v in transform)
    ):
        raise ValueError("Invalid NanoDet image geometry")
    top, left, rh, rw = transform
    if not (
        1 <= rh <= INPUT_SIZE
        and 1 <= rw <= INPUT_SIZE
        and top == (INPUT_SIZE - rh) // 2
        and left == (INPUT_SIZE - rw) // 2
    ):
        raise ValueError("Invalid centered NanoDet letterbox")
    classes, logits = [], []
    for level, stride in enumerate(STRIDES):
        n = (INPUT_SIZE // stride) ** 2
        cls, box = outputs[2 * level : 2 * level + 2]
        for array, expected in ((cls, (1, n, 80)), (box, (1, n, 32))):
            if (
                not isinstance(array, np.ndarray)
                or array.shape != expected
                or array.dtype.kind != "f"
                or not np.isfinite(array).all()
            ):
                raise ValueError("Invalid NanoDet output shape, type or finite range")
        if np.any(cls < 0) or np.any(cls > 1):
            raise ValueError("NanoDet class scores must lie in [0,1]")
        classes.append(cls[0])
        logits.append(box[0])
    candidates, labels, scores, selected = _select_candidates(
        classes, logits, settings.score_threshold, settings.pre_nms_top_k
    )
    if not candidates.size:
        return ()
    selected = selected.reshape(-1, 4, 8)
    if np.any(np.abs(selected) > 1e4):
        raise ValueError("NanoDet produced unbounded regression logits")
    # Subtracting the maximum avoids overflow; selected logits are bounded first.
    distances = _distribution_distances(selected)
    anchors, strides = _anchors()
    distances *= strides[candidates, None]
    points = anchors[candidates]
    boxes = np.column_stack((points - distances[:, :2], points + distances[:, 2:]))
    boxes = np.clip(boxes, 0, INPUT_SIZE)
    boxes[:, (0, 2)] = np.clip((boxes[:, (0, 2)] - left) * (w / rw), 0, w)
    boxes[:, (1, 3)] = np.clip((boxes[:, (1, 3)] - top) * (h / rh), 0, h)
    valid = (boxes[:, 2] > boxes[:, 0]) & (boxes[:, 3] > boxes[:, 1])
    boxes = boxes[valid]
    labels, scores = labels[valid], scores[valid]
    kept = _nms(boxes, labels, settings.max_detections, settings.nms_iou)
    return tuple(
        Detection(
            int(labels[i]),
            COCO_LABELS[labels[i]],
            float(scores[i]),
            tuple(float(v) for v in boxes[i]),
        )
        for i in kept
    )


class NanoDetDetector:
    def __init__(
        self, model_path: str | Path, settings: DetectionSettings | None = None
    ):
        if tuple(int(x) for x in cv2.__version__.split(".")[:2]) < (4, 10):
            raise RuntimeError("NanoDet adapter requires OpenCV >=4.10")
        self.settings = settings if settings is not None else DetectionSettings()
        start = time.perf_counter()
        payload = _verified_model_bytes(model_path, MODEL_SIZE_BYTES, MODEL_SHA256)
        self._net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
        self._net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self._net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        if tuple(self._net.getUnconnectedOutLayersNames()) != OUTPUT_NAMES:
            raise ValueError("Unexpected NanoDet export output names")
        self.load_wall_seconds = time.perf_counter() - start

    def detect(self, frame: np.ndarray) -> tuple[Detection, ...]:
        size = bgr_frame_size(frame)
        blob, transform = prepare_input(frame)
        self._net.setInput(blob)
        outputs = self._net.forward(OUTPUT_NAMES)
        return decode_output(outputs, size, transform, self.settings)

    def metadata(self) -> dict:
        return {
            "model_id": MODEL_ID,
            "model_sha256": MODEL_SHA256,
            "model_size_bytes": MODEL_SIZE_BYTES,
            "input_size": [INPUT_SIZE, INPUT_SIZE],
            "backend": "opencv_cpu",
            "settings": asdict(self.settings),
            "output_names": list(OUTPUT_NAMES),
            "preprocessing": {
                "color": "RGB",
                "mean": list(MEAN),
                "std": list(STD),
                "letterbox": "center_black_inter_area",
            },
            "postprocessing": "global_top_k_class_aware_nms",
            "load_wall_seconds": self.load_wall_seconds,
            "score_calibrated": False,
        }
