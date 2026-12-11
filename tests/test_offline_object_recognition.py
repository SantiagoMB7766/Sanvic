import json
import os

import cv2
import numpy as np
import pytest

from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import (
    MODEL_ID,
    InsufficientDetail,
    InvalidCrop,
    MobileNetEmbedding,
    _prepare_input,
    recognize,
)
from tools import recognition_lab


def _bgr_crop():
    crop = np.zeros((32, 64, 3), dtype=np.uint8)
    crop[:, 32:] = [0, 0, 255]
    return crop


def test_preprocess_preserves_bgr_input_and_letterboxes_normalized_rgb():
    crop = _bgr_crop()
    before = crop.copy()
    blob = _prepare_input(crop)
    assert blob.shape == (1, 3, 224, 224)
    assert blob.dtype == np.float32
    assert np.array_equal(crop, before)
    assert np.count_nonzero(blob[:, :, :56, :]) == 0
    assert np.count_nonzero(blob[:, :, 168:, :]) == 0
    assert np.allclose(blob[0, :, 100, 180], np.array([0.515, -0.456, -0.406]) / [0.229, 0.224, 0.225])


@pytest.mark.parametrize(("shape", "error"), [
    ((32, 32), InvalidCrop),
    ((32, 4097, 3), InvalidCrop),
    ((8, 24, 3), InsufficientDetail),
    ((32, 32, 3), InsufficientDetail),
])
def test_invalid_or_uninformative_crops_are_rejected(shape, error):
    with pytest.raises(error):
        _prepare_input(np.zeros(shape, dtype=np.uint8))


@pytest.mark.parametrize(("query", "label", "candidate", "reason"), [
    ([1.0, 0.0, 0.0], "botella", "botella", None),
    ([0.1, 0.0, 1.0], None, "botella", "low_similarity"),
    ([1.0, 0.9, 0.0], None, "botella", "low_margin"),
    ([1.0, 1.0, 0.0], None, None, "tie"),
])
def test_recognize_uses_prototype_rejection_and_preserves_unique_candidate(query, label, candidate, reason):
    catalog = ObjectPrototypes(3)
    catalog.add("botella", np.array([1.0, 0.0, 0.0]))
    catalog.add("taza", np.array([0.0, 1.0, 0.0]))
    result = recognize(catalog, np.array(query), min_similarity=0.6, min_margin=0.1)
    assert (result.label, result.candidate, result.reason) == (label, candidate, reason)


def test_missing_prototype_has_no_cosine_score():
    result = recognize(ObjectPrototypes(2), np.array([1, 0]), min_similarity=0.6, min_margin=0.1)
    assert (result.label, result.similarity, result.reason) == (None, None, "no_usable_prototype")


def test_unverified_weights_fail_before_native_parser(tmp_path, monkeypatch):
    def unexpected_parser(_):
        pytest.fail("unverified weights reached native parser")

    monkeypatch.setattr(cv2.dnn, "readNetFromONNX", unexpected_parser)
    path = tmp_path / "weights.onnx"
    path.write_bytes(b"not the approved model")
    with pytest.raises(ValueError, match="SHA-256"):
        MobileNetEmbedding(path)


@pytest.mark.parametrize(("output", "error", "match"), [
    (np.ones((1024,), np.float32), ValueError, "shape or type"),
    (np.ones((1, 1024), np.int32), ValueError, "shape or type"),
    (np.full((1, 1024), np.nan, np.float32), ValueError, "nonfinite"),
    (np.zeros((1, 1024), np.float32), InsufficientDetail, "zero embedding"),
])
def test_invalid_network_outputs_are_rejected(output, error, match):
    class NetworkDouble:
        def setInput(self, blob):
            assert blob.shape == (1, 3, 224, 224)

        def forward(self, name):
            assert name == "onnx_node!/flatten/Flatten"
            return output

    extractor = MobileNetEmbedding.__new__(MobileNetEmbedding)
    extractor._net = NetworkDouble()
    with pytest.raises(error, match=match):
        extractor.extract(_bgr_crop())


@pytest.mark.parametrize(("query", "reason", "code"), [
    ("known", None, 0),
    ("flat", "insufficient_detail", 0),
    ("broken", "invalid_image", 2),
])
def test_cli_reports_label_comparison_and_abstention(query, reason, code, tmp_path, monkeypatch, capsys):
    class ExtractorDouble:
        dimension = 2

        def __init__(self, path):
            assert path.name == "local.onnx"

        def extract(self, image):
            _prepare_input(image)
            return np.array([1.0, 0.0])

    monkeypatch.setattr(recognition_lab, "MobileNetEmbedding", ExtractorDouble)
    # Do not change global OpenCV settings in the pytest process.
    monkeypatch.setattr(cv2, "setNumThreads", lambda _: None)
    monkeypatch.setattr(cv2.ocl, "setUseOpenCL", lambda _: None)
    known = tmp_path / "known.png"
    flat = tmp_path / "flat.png"
    broken = tmp_path / "broken.png"
    assert cv2.imwrite(str(known), _bgr_crop())
    assert cv2.imwrite(str(flat), np.zeros((32, 32, 3), np.uint8))
    broken.write_bytes(b"not a PNG")
    image = {"known": known, "flat": flat, "broken": broken}[query]
    assert recognition_lab.main([
        "--weights", "local.onnx", "--example", f"botella={known}", "--image", str(image),
        "--compare", str(known), "--min-similarity", "0.6", "--min-margin", "0.08",
    ]) == code
    result = json.loads(capsys.readouterr().out)
    assert result["model"] == MODEL_ID
    assert result["label"] == ("botella" if reason is None else None)
    assert result["abstained"] is (reason is not None)
    assert result["reason"] == reason
    assert result["pair_similarity"] == (1.0 if reason is None else None)


def test_exact_local_onnx_produces_reproducible_unit_embedding():
    weights = os.environ.get("SANVIC_RECOGNITION_MODEL")
    if not weights:
        pytest.skip("set SANVIC_RECOGNITION_MODEL to the exact local ONNX export")
    extractor = MobileNetEmbedding(weights)
    first = extractor.extract(_bgr_crop())
    second = extractor.extract(_bgr_crop())
    catalog = ObjectPrototypes(extractor.dimension)
    catalog.add("control", first)
    result = recognize(catalog, second, min_similarity=0.99, min_margin=0.0)
    assert np.array_equal(first, second)
    assert np.linalg.norm(first) == pytest.approx(1.0)
    assert result.label == "control"
