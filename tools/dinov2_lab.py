"""Pinned CPU-only DINOv2-Small extractor for the offline experiment."""

from pathlib import Path

import numpy as np

from sanvic.detection import _verified_model_bytes
from sanvic.images import bgr_frame_size
from sanvic.offline_object_recognition import (
    InsufficientDetail, InvalidCrop, _prepare_input,
)
from sanvic.recognition_catalog import DINOV2_DIMENSION, DINOV2_ID, DINOV2_REVISION, DINOV2_SHA256

MODEL_ID = f"{DINOV2_ID}@{DINOV2_REVISION}"
MODEL_SHA256 = DINOV2_SHA256
MODEL_BYTES = 88_249_960
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def _center_crop_input(crop: np.ndarray) -> np.ndarray:
    """Pinned model-card preprocessing: bicubic, short side 256, center 224."""
    from PIL import Image

    try:
        height, width = bgr_frame_size(crop)
    except ValueError as error:
        raise InvalidCrop(str(error)) from error
    if max(height, width) > 4096 or height * width > 16_000_000:
        raise InvalidCrop("crop exceeds pixel budget")
    short, long = min(height, width), max(height, width)
    if short < 16 or round(224 * short / long) < 16:
        raise InsufficientDetail("crop is too small or narrow")
    longer = 256 * long // short
    size = (256, longer) if width < height else (longer, 256)
    image = Image.fromarray(crop[:, :, ::-1]).resize(size, Image.Resampling.BICUBIC)
    x, y = ((edge - 224) // 2 for edge in size)
    rgb = np.asarray(image.crop((x, y, x + 224, y + 224)))
    if np.all(rgb == rgb[0, 0]):
        raise InsufficientDetail("center crop contains no spatial variation")
    normalized = (rgb.astype(np.float32) / 255.0 - _MEAN) / _STD
    return np.ascontiguousarray(normalized.transpose(2, 0, 1)[None])


class DinoV2Embedding:
    """A serial, process-local extractor; no downloads or catalog access."""

    dimension = DINOV2_DIMENSION

    def __init__(self, path: Path, *, letterbox: bool = False) -> None:
        payload = _verified_model_bytes(path, MODEL_BYTES, MODEL_SHA256)
        import torch
        from safetensors.torch import load
        from transformers import Dinov2Config, Dinov2Model

        torch.set_num_threads(1)
        config = Dinov2Config(
            image_size=518, patch_size=14, hidden_size=self.dimension, num_hidden_layers=12,
            num_attention_heads=6, mlp_ratio=4, layer_norm_eps=1e-6,
        )
        self._model, info = Dinov2Model.from_pretrained(
            None, config=config, state_dict=load(payload), local_files_only=True,
            output_loading_info=True, attn_implementation="eager",
        )
        if any(info.values()):
            raise ValueError(f"checkpoint does not match the pinned architecture: {info}")
        self._model.eval()
        self._torch = torch
        self._prepare = _prepare_input if letterbox else _center_crop_input

    def extract(self, crop: np.ndarray) -> np.ndarray:
        pixels = self._torch.from_numpy(self._prepare(crop))
        with self._torch.inference_mode():
            token = self._model(pixel_values=pixels).last_hidden_state[0, 0].numpy()
        vector = token.astype(np.float64)
        if vector.shape != (self.dimension,) or not np.isfinite(vector).all():
            raise ValueError("unexpected DINOv2 CLS embedding")
        norm = np.linalg.norm(vector)
        if norm == 0:
            raise InsufficientDetail("DINOv2 returned a zero embedding")
        return vector / norm
