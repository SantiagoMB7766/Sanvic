"""Experimental, local recognition of pre-cropped inanimate objects."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .detection import _verified_model_bytes
from .images import bgr_frame_size
from .object_prototypes import ObjectPrototypes

MODEL_ID = "mobilenetv3_small_100.lamb_in1k/onnx-op17/letterbox224-v1"
MODEL_SHA256 = "6bfccfd39c49295c353ee96da83eaa47b1a4f2fbbfc300f39779ca8dee9c73b7"
MODEL_BYTES = 10_178_712
PREPROCESSING_VERSION = "letterbox224-v1"
NORMALIZATION_VERSION = "imagenet-rgb-and-unit-l2-v1"
_FEATURE_LAYER = "onnx_node!/flatten/Flatten"
_SIDE = 224
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class InvalidCrop(ValueError):
    """Crop does not meet the extractor's input contract."""


class InsufficientDetail(ValueError):
    """Valid image with too little usable information for this experiment."""


def _prepare_input(crop: np.ndarray) -> np.ndarray:
    try:
        height, width = bgr_frame_size(crop)
    except ValueError as error:
        raise InvalidCrop(str(error)) from error
    if max(height, width) > 4096 or height * width > 16_000_000:
        raise InvalidCrop("crop exceeds pixel budget")
    scale = _SIDE / max(height, width)
    new_height, new_width = round(height * scale), round(width * scale)
    if min(height, width, new_height, new_width) < 16:
        raise InsufficientDetail("crop is too small or narrow")
    resized = cv2.resize(crop, (new_width, new_height), interpolation=cv2.INTER_CUBIC)
    if np.all(resized == resized[0, 0]):
        raise InsufficientDetail("crop contains no spatial variation")
    rgb = resized[:, :, ::-1].astype(np.float32) / 255.0
    y = (_SIDE - new_height) // 2
    x = (_SIDE - new_width) // 2
    blob = np.zeros((1, 3, _SIDE, _SIDE), dtype=np.float32)
    blob[0, :, y:y + new_height, x:x + new_width] = ((rgb - _MEAN) / _STD).transpose(2, 0, 1)
    return blob


class MobileNetEmbedding:
    """Extract unit embeddings for uint8 BGR crops. Use one instance serially."""

    dimension = 1024

    def __init__(self, path: str | Path) -> None:
        payload = _verified_model_bytes(path, MODEL_BYTES, MODEL_SHA256)
        self._net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
        self._net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self._net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        if self._net.getLayerId(_FEATURE_LAYER) <= 0:
            raise ValueError("expected pre-classifier feature layer")

    def extract(self, crop: np.ndarray) -> np.ndarray:
        """Return an independent float64 vector in this model's embedding space."""
        self._net.setInput(_prepare_input(crop))
        output = self._net.forward(_FEATURE_LAYER)
        if output.shape != (1, self.dimension) or output.dtype != np.float32:
            raise ValueError("unexpected embedding shape or type")
        vector = output[0].astype(np.float64)
        if not np.isfinite(vector).all():
            raise ValueError("nonfinite embedding")
        norm = np.linalg.norm(vector)
        if norm == 0:
            raise InsufficientDetail("network produced a zero embedding")
        return vector / norm


@dataclass(frozen=True, slots=True)
class RecognitionResult:
    """Similarity and margin are cosine scores, not calibrated probabilities."""

    label: str | None
    candidate: str | None
    similarity: float | None
    margin: float | None
    reason: str | None


def recognize(
    catalog: ObjectPrototypes, vector: np.ndarray, *, min_similarity: float, min_margin: float,
) -> RecognitionResult:
    """Score an embedding against a catalog built with the same extractor."""
    result = catalog.predict(vector, min_similarity=min_similarity, min_margin=min_margin)
    if result.label is not None:
        return RecognitionResult(result.label, result.label, result.similarity, result.margin, None)
    if result.margin == 0:
        return RecognitionResult(None, None, result.similarity, result.margin, "tie")

    # ObjectPrototypes suppresses the top label on rejection. Query it with
    # permissive thresholds for diagnostics only; never promote that label.
    candidate = catalog.predict(vector, min_similarity=-1.0, min_margin=0.0).label
    if candidate is None:
        return RecognitionResult(None, None, None, None, "no_usable_prototype")
    reason = "low_similarity" if result.similarity < min_similarity else "low_margin"
    return RecognitionResult(None, candidate, result.similarity, result.margin, reason)
