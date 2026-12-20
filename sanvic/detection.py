"""Explicit, local YOLOX inference through OpenCV DNN on CPU.

Only the raw-output OpenCV Zoo YOLOX-S export is supported. Model files are
not bundled or downloaded. See docs/DETECTORES.md for the model contract,
upstream attribution and the distinction between scores and probabilities.
"""

from collections import deque
from dataclasses import asdict, dataclass
from functools import lru_cache
import hashlib
import math
from pathlib import Path
import time
from typing import Protocol

import cv2
import numpy as np

from .images import bgr_frame_size
from .cadence import _finite_number


MODEL_ID = "opencv-zoo-yolox-s-2022nov"
MODEL_SHA256 = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
MODEL_SIZE_BYTES = 35_858_002
INPUT_SIZE = 640
COCO_LABELS = (
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "airplane",
    "bus",
    "train",
    "truck",
    "boat",
    "traffic light",
    "fire hydrant",
    "stop sign",
    "parking meter",
    "bench",
    "bird",
    "cat",
    "dog",
    "horse",
    "sheep",
    "cow",
    "elephant",
    "bear",
    "zebra",
    "giraffe",
    "backpack",
    "umbrella",
    "handbag",
    "tie",
    "suitcase",
    "frisbee",
    "skis",
    "snowboard",
    "sports ball",
    "kite",
    "baseball bat",
    "baseball glove",
    "skateboard",
    "surfboard",
    "tennis racket",
    "bottle",
    "wine glass",
    "cup",
    "fork",
    "knife",
    "spoon",
    "bowl",
    "banana",
    "apple",
    "sandwich",
    "orange",
    "broccoli",
    "carrot",
    "hot dog",
    "pizza",
    "donut",
    "cake",
    "chair",
    "couch",
    "potted plant",
    "bed",
    "dining table",
    "toilet",
    "tv",
    "laptop",
    "mouse",
    "remote",
    "keyboard",
    "cell phone",
    "microwave",
    "oven",
    "toaster",
    "sink",
    "refrigerator",
    "book",
    "clock",
    "vase",
    "scissors",
    "teddy bear",
    "hair drier",
    "toothbrush",
)


@dataclass(frozen=True, slots=True)
class DetectionSettings:
    score_threshold: float = 0.4
    nms_iou: float = 0.5
    max_detections: int = 50
    pre_nms_top_k: int = 300

    def __post_init__(self) -> None:
        if (
            not _finite_number(self.score_threshold)
            or not 0 < self.score_threshold <= 1
            or not _finite_number(self.nms_iou)
            or not 0 < self.nms_iou <= 1
            or type(self.max_detections) is not int
            or type(self.pre_nms_top_k) is not int
            or not 1 <= self.max_detections <= self.pre_nms_top_k <= 1000
        ):
            raise ValueError("Invalid object detection settings")


@dataclass(frozen=True, slots=True)
class Detection:
    class_id: int
    label: str
    score: float
    box_xyxy: tuple[float, float, float, float]


@lru_cache(maxsize=1)
def _grid() -> tuple[np.ndarray, np.ndarray]:
    """Raw YOLOX cells in row-major order, strides 8, 16 and 32."""
    cells, strides = [], []
    for stride in (8, 16, 32):
        side = INPUT_SIZE // stride
        x, y = np.meshgrid(np.arange(side), np.arange(side))
        cells.append(np.column_stack((x.ravel(), y.ravel())))
        strides.append(np.full((side * side, 1), stride))
    grid = np.concatenate(cells).astype(np.float64)
    expanded = np.concatenate(strides).astype(np.float64)
    grid.setflags(write=False)
    expanded.setflags(write=False)
    return grid, expanded


def prepare_input(frame: np.ndarray) -> tuple[np.ndarray, tuple[float, float]]:
    """RGB, unnormalized 0..255, top-left letterbox with value 114.

    Return exact horizontal/vertical resize scales to undo integer rounding.
    Only the fixed network canvas is converted to float32, not the full input.
    """
    height, width = bgr_frame_size(frame)
    ratio = min(INPUT_SIZE / width, INPUT_SIZE / height)
    resized_width = max(1, int(width * ratio))
    resized_height = max(1, int(height * ratio))
    if height == width == INPUT_SIZE:
        # The canvas is already complete; blobFromImage does not mutate BGR.
        canvas = frame
    else:
        canvas = np.full((INPUT_SIZE, INPUT_SIZE, 3), 114, dtype=np.uint8)
        roi = canvas[:resized_height, :resized_width]
        if (resized_width, resized_height) == (width, height):
            roi[:] = frame
        else:
            resized = cv2.resize(
                frame, (resized_width, resized_height), dst=roi,
                interpolation=cv2.INTER_LINEAR,
            )
            if resized is not roi:
                roi[:] = resized
    blob = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    return blob, (resized_width / width, resized_height / height)


def _nms(
    boxes: np.ndarray, classes: np.ndarray, limit: int, threshold: float
) -> list[int]:
    """Class-aware greedy NMS on score-sorted, positive-area clipped boxes."""
    pending = np.arange(len(boxes))
    kept = []
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    single_class = not pending.size or bool(np.all(classes == classes[0]))
    while pending.size and len(kept) < limit:
        index = int(pending[0])
        kept.append(index)
        pending = pending[1:]
        if not pending.size:
            break
        same_class = None if single_class else classes[pending] == classes[index]
        competitors = pending if single_class else pending[same_class]
        if not competitors.size:
            continue
        overlap_size = np.maximum(
            0,
            np.minimum(boxes[index, 2:], boxes[competitors, 2:])
            - np.maximum(boxes[index, :2], boxes[competitors, :2]),
        )
        intersection = overlap_size[:, 0] * overlap_size[:, 1]
        iou = intersection / (areas[index] + areas[competitors] - intersection)
        if single_class:
            suppress = iou > threshold
        else:
            suppress = np.zeros(pending.size, dtype=bool)
            suppress[same_class] = iou > threshold
        pending = pending[~suppress]
    return kept


def _stable_top_k(scores: np.ndarray, indices: np.ndarray, top_k: int) -> np.ndarray:
    """Rank finite scores from ascending indices, preserving the original ties."""
    values = scores[indices]
    if len(indices) >= 2048 and len(indices) > 4 * top_k:
        if values[0] == values[-1] and np.all(values == values[0]):
            return indices[:top_k]
        # Partition finds the cutoff, not a stable subset. Select all scores
        # above it and only the earliest remaining ties in original row order.
        cutoff = np.partition(values, len(values) - top_k)[len(values) - top_k]
        higher = values > cutoff
        needed = top_k - int(np.count_nonzero(higher))
        ties = np.flatnonzero(values == cutoff)[:needed]
        higher[ties] = True
        indices = indices[higher]
        values = values[higher]
    return indices[np.argsort(-values, kind="stable")[:top_k]]


def _rank_candidates(
    raw: np.ndarray, threshold: float, top_k: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rank valid scores, retaining original rows and stable tie order."""
    # With validated objectness and classes in [0,1], multiplication cannot
    # produce a score above objectness. Use the same dtype comparison as the
    # final score threshold. Keep the dense path to avoid a large gather.
    eligible = np.flatnonzero(raw[:, 4] >= threshold)
    sparse = eligible.size < len(raw) // 2
    if sparse and type(raw) is np.ndarray:
        if not eligible.size:
            # Multiplication on floating arrays returns native byte order.
            return eligible, np.empty_like(eligible), np.empty(0, dtype=raw.dtype.newbyteorder("="))
        # Gather only class columns into contiguous rows. Gathering all 85
        # columns then slicing off geometry can make argmax copy them again.
        class_rows = raw[:, 5:][eligible]
        classes = np.argmax(class_rows, axis=1)
        scores = raw[eligible, 4] * class_rows[np.arange(len(eligible)), classes]
    else:
        rows = raw[eligible] if sparse else raw
        classes = np.argmax(rows[:, 5:], axis=1)
        scores = rows[:, 4] * rows[np.arange(len(rows)), classes + 5]
    indices = np.flatnonzero(scores >= threshold)
    indices = _stable_top_k(scores, indices, top_k)
    return (eligible[indices] if sparse else indices, classes[indices], scores[indices])


def decode_output(
    output: np.ndarray,
    frame_size: tuple[int, int],
    scales: tuple[float, float],
    settings: DetectionSettings,
) -> tuple[Detection, ...]:
    """Decode the fixed (1,8400,85) raw export without modifying its buffer.

    Score = objectness * maximum class score. Keep at most pre_nms_top_k
    candidates before class-aware NMS, then at most max_detections results.
    Scores are not calibrated probabilities of an event or of culpability.
    """
    if (
        not isinstance(output, np.ndarray)
        or output.shape != (1, 8400, 85)
        or output.dtype.kind != "f"
        or not np.isfinite(output).all()
    ):
        raise ValueError("Expected finite raw YOLOX output of shape (1,8400,85)")
    height, width = frame_size
    if (
        type(height) is not int
        or type(width) is not int
        or min(height, width) <= 0
        or not all(math.isfinite(value) and value > 0 for value in scales)
    ):
        raise ValueError("Invalid image dimensions or resize scales")
    raw = output[0]
    # Finiteness and a non-empty fixed shape were checked above. Reductions
    # cover even rows discarded by ranking, without two 8400×81 masks.
    probabilities = raw[:, 4:]
    if np.min(probabilities) < 0 or np.max(probabilities) > 1:
        raise ValueError("Expected objectness and class scores in [0,1]")
    candidates, chosen_classes, chosen_scores = _rank_candidates(
        raw, settings.score_threshold, settings.pre_nms_top_k
    )
    if not candidates.size:
        return ()
    selected = raw[candidates, :4].astype(np.float64)
    # Reject pathological geometry before exponentiation instead of hiding overflow.
    if np.any(np.abs(selected[:, 2:]) > 50) or np.any(np.abs(selected[:, :2]) > 1e6):
        raise ValueError("Model produced unbounded box geometry")
    grid, strides = _grid()
    centers = (selected[:, :2] + grid[candidates]) * strides[candidates]
    sizes = np.exp(selected[:, 2:]) * strides[candidates]
    boxes = np.column_stack((centers - sizes / 2, centers + sizes / 2))
    boxes[:, (0, 2)] = np.clip(boxes[:, (0, 2)] / scales[0], 0, width)
    boxes[:, (1, 3)] = np.clip(boxes[:, (1, 3)] / scales[1], 0, height)
    valid = (boxes[:, 2] > boxes[:, 0]) & (boxes[:, 3] > boxes[:, 1])
    boxes = boxes[valid]
    chosen_classes = chosen_classes[valid]
    chosen_scores = chosen_scores[valid]
    kept = _nms(boxes, chosen_classes, settings.max_detections, settings.nms_iou)
    return tuple(
        Detection(
            int(chosen_classes[i]),
            COCO_LABELS[chosen_classes[i]],
            float(chosen_scores[i]),
            tuple(float(v) for v in boxes[i]),
        )
        for i in kept
    )


def _verified_model_bytes(model_path: str | Path, size: int, sha256: str) -> bytes:
    """Bound the read and pass exactly the verified bytes to the native parser."""
    path = Path(model_path)
    if not path.is_file():
        raise ValueError("Expected an existing local ONNX model file")
    with path.open("rb") as handle:
        payload = handle.read(size + 1)
    if len(payload) != size or hashlib.sha256(payload).hexdigest() != sha256:
        raise ValueError("Model size/SHA-256 mismatch; use the documented export")
    return payload


class YoloXDetector:
    """Single-threaded local CPU adapter; construction never connects to a server."""

    def __init__(
        self, model_path: str | Path, settings: DetectionSettings | None = None
    ) -> None:
        self.settings = settings if settings is not None else DetectionSettings()
        start = time.perf_counter()
        payload = _verified_model_bytes(model_path, MODEL_SIZE_BYTES, MODEL_SHA256)
        self._net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
        self._net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self._net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        self.load_wall_seconds = time.perf_counter() - start

    def detect(self, frame: np.ndarray) -> tuple[Detection, ...]:
        size = bgr_frame_size(frame)
        blob, scales = prepare_input(frame)
        self._net.setInput(blob)
        output = self._net.forward()
        return decode_output(output, size, scales, self.settings)

    def metadata(self) -> dict:
        return {
            "model_id": MODEL_ID,
            "model_sha256": MODEL_SHA256,
            "model_size_bytes": MODEL_SIZE_BYTES,
            "input_size": [INPUT_SIZE, INPUT_SIZE],
            "backend": "opencv_cpu",
            "settings": asdict(self.settings),
            "load_wall_seconds": self.load_wall_seconds,
            "score_calibrated": False,
        }


class ObjectDetector(Protocol):
    def detect(self, frame: np.ndarray) -> tuple[Detection, ...]: ...
    def metadata(self) -> dict: ...


@dataclass(frozen=True, slots=True)
class ObjectObservation:
    timestamp: float
    frame_width: int
    frame_height: int
    detections: tuple[Detection, ...]


class DetectionSession:
    """Record a bounded tail of inferred frames; no tracking or identity state."""

    def __init__(
        self, detector: ObjectDetector, max_frames: int = 64, max_fps: float = 1
    ) -> None:
        if type(max_frames) is not int or not 1 <= max_frames <= 4096:
            raise ValueError(
                "Object observation capacity must be an integer in [1,4096]"
            )
        if not _finite_number(max_fps) or not 0 < max_fps <= 60:
            raise ValueError("Object inference FPS must be finite and in (0,60]")
        self.detector = detector
        self.max_fps = max_fps
        self._observations: deque[ObjectObservation] = deque(maxlen=max_frames)
        self.frames_inferred = 0
        self.detections_total = 0
        self.inference_wall_seconds = 0.0
        self.max_inference_wall_seconds = 0.0
        self._last_time = -math.inf
        self._last_inferred_time = -math.inf
        self.rate_limited_frames = 0

    def observe(self, frame: np.ndarray, now: float) -> tuple[Detection, ...] | None:
        if not _finite_number(now) or now < 0 or now < self._last_time:
            raise ValueError(
                "Object observation time must be finite, nonnegative and monotonic"
            )
        height, width = bgr_frame_size(frame)
        if now - self._last_inferred_time + 1e-9 < 1 / self.max_fps:
            self.rate_limited_frames += 1
            self._last_time = now
            return None
        start = time.perf_counter()
        detections = self.detector.detect(frame)
        elapsed = time.perf_counter() - start
        self._observations.append(ObjectObservation(now, width, height, detections))
        self.frames_inferred += 1
        self.detections_total += len(detections)
        self.inference_wall_seconds += elapsed
        self.max_inference_wall_seconds = max(self.max_inference_wall_seconds, elapsed)
        self._last_time = now
        self._last_inferred_time = now
        return detections

    def summary(self) -> dict:
        return {
            "enabled": True,
            "schema_version": 1,
            **self.detector.metadata(),
            "frames_inferred": self.frames_inferred,
            "max_inference_fps": self.max_fps,
            "rate_limited_selected_frames": self.rate_limited_frames,
            "detections_counted_across_frames": self.detections_total,
            "retained_frames": len(self._observations),
            "evicted_frames": self.frames_inferred - len(self._observations),
            "inference_wall_seconds": self.inference_wall_seconds,
            "mean_inference_wall_seconds": (
                self.inference_wall_seconds / self.frames_inferred
                if self.frames_inferred
                else None
            ),
            "max_inference_wall_seconds": (
                self.max_inference_wall_seconds if self.frames_inferred else None
            ),
            "observations": [asdict(item) for item in self._observations],
        }
