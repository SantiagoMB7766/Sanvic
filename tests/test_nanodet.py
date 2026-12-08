import hashlib
import os
from unittest.mock import Mock, patch

import numpy as np
import pytest

from sanvic.detection import DetectionSettings
from sanvic.nanodet import (
    INPUT_SIZE,
    MEAN,
    OUTPUT_NAMES,
    STD,
    NanoDetDetector,
    decode_output,
    prepare_input,
)
from sanvic.synthetic import stop_sign_frame


def tensors():
    out = []
    for stride in (8, 16, 32):
        n = (416 // stride) ** 2
        out += [
            np.zeros((1, n, 80), dtype=np.float32),
            np.zeros((1, n, 32), dtype=np.float32),
        ]
    return out


def decode(out, settings=None, size=(416, 416), geometry=(0, 0, 416, 416)):
    return decode_output(out, size, geometry, settings or DetectionSettings())


def test_rgb_normalization_matches_reference_without_mutating_original():
    frame = np.full((208, 416, 3), (0, 20, 255), dtype=np.uint8)
    original = frame.copy()
    blob, transform = prepare_input(frame)
    assert transform == (104, 0, 208, 416)
    assert blob.shape == (1, 3, 416, 416) and blob.dtype == np.float32
    assert blob[0, :, 104, 0] == pytest.approx((np.array([255, 20, 0]) - MEAN) / STD)
    assert blob[0, :, 0, 0] == pytest.approx(-np.array(MEAN) / STD)
    np.testing.assert_array_equal(frame, original)


@pytest.mark.parametrize("shape", [(5000, 1, 3), (1, 5000, 3), (11, 9, 3), (9, 11, 3)])
def test_canvas_geometry_is_bounded_even_for_thin_frames(shape):
    blob, (top, left, h, w) = prepare_input(np.zeros(shape, dtype=np.uint8))
    assert max(h, w) == INPUT_SIZE and min(h, w) >= 1
    assert (top, left) == ((416 - h) // 2, (416 - w) // 2)
    assert blob.shape == (1, 3, 416, 416)


@pytest.mark.parametrize("level,stride", [(0, 8), (1, 16), (2, 32)])
def test_distribution_geometry_and_uniform_logits_at_every_scale(level, stride):
    out = tensors()
    out[2 * level][0, 0, 11] = 0.9
    before = [a.copy() for a in out]
    result = decode(out)
    assert len(result) == 1 and result[0].class_id == 11
    center = (stride - 1) / 2
    assert result[0].box_xyxy == pytest.approx(
        (0, 0, center + 3.5 * stride, center + 3.5 * stride)
    )
    for a, b in zip(out, before):
        np.testing.assert_array_equal(a, b)


def test_stable_softmax_handles_large_logits_and_unletterboxes_exact_resize():
    out = tensors()
    index = 26 * 52 + 26
    out[0][0, index, 11] = 0.8
    values = np.full((4, 8), -1000, dtype=np.float32)
    values[:, 3] = 1000
    out[1][0, index] = values.ravel()
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        result = decode(out, size=(320, 640), geometry=(104, 0, 208, 416))
    center = 26 * 8 + 3.5
    assert result[0].box_xyxy == pytest.approx(
        (
            (center - 24) / 0.65,
            (center - 24 - 104) / 0.65,
            (center + 24) / 0.65,
            (center + 24 - 104) / 0.65,
        )
    )


def test_class_aware_nms_threshold_top_k_and_stable_score_ties():
    out = tensors()
    for i, (cls, score) in enumerate([(11, 0.9), (11, 0.8), (2, 0.9)]):
        out[0][0, 20 * 52 + 20 + i, cls] = score
    result = decode(out)
    assert [r.class_id for r in result] == [11, 2]
    assert len(decode(out, DetectionSettings(max_detections=1))) == 1
    assert len(decode(out, DetectionSettings(max_detections=1, pre_nms_top_k=1))) == 1
    assert len(decode(out, DetectionSettings(score_threshold=0.9))) == 2


def test_padding_candidates_are_removed_and_empty_is_a_valid_inference():
    out = tensors()
    assert decode(out) == ()
    out[0][0, 0, 11] = 0.9
    assert decode(out, size=(208, 416), geometry=(104, 0, 208, 416)) == ()


@pytest.mark.parametrize(
    "failure", ["missing", "wrong_shape", "int", "nan", "inf", "score", "logit"]
)
def test_invalid_export_tensors_fail_before_decoding(failure):
    out = tensors()
    out[0][0, 0, 11] = 0.9
    if failure == "missing":
        out.pop()
    elif failure == "wrong_shape":
        out[4] = np.zeros((1, 36, 80), dtype=np.float32)
    elif failure == "int":
        out[1] = out[1].astype(int)
    elif failure == "nan":
        out[3][0, 0, 0] = float("nan")
    elif failure == "inf":
        out[2][0, 0, 0] = float("inf")
    elif failure == "score":
        out[0][0, 0, 0] = 1.01
    else:
        out[1][0, 0, 0] = 1e5
    with pytest.raises(ValueError):
        decode(out)


def test_model_integrity_and_exact_bytes_precede_native_parser(tmp_path, monkeypatch):
    payload = b"test-nanodet-payload"
    path = tmp_path / "model.onnx"
    path.write_bytes(payload)
    with patch("sanvic.nanodet.cv2.dnn.readNetFromONNX") as parser:
        with pytest.raises(ValueError):
            NanoDetDetector(path)
    parser.assert_not_called()
    monkeypatch.setattr("sanvic.nanodet.MODEL_SIZE_BYTES", len(payload))
    monkeypatch.setattr(
        "sanvic.nanodet.MODEL_SHA256", hashlib.sha256(payload).hexdigest()
    )
    net = Mock()
    net.getUnconnectedOutLayersNames.return_value = OUTPUT_NAMES
    net.forward.return_value = tensors()
    with patch("sanvic.nanodet.cv2.dnn.readNetFromONNX", return_value=net) as parser:
        detector = NanoDetDetector(path)
        assert parser.call_args.args[0].tobytes() == payload
    assert detector.detect(np.zeros((12, 8, 3), dtype=np.uint8)) == ()
    net.forward.assert_called_once_with(OUTPUT_NAMES)
    assert str(path) not in str(detector.metadata())
    net.getUnconnectedOutLayersNames.return_value = ("wrong",)
    with patch("sanvic.nanodet.cv2.dnn.readNetFromONNX", return_value=net):
        with pytest.raises(ValueError):
            NanoDetDetector(path)


def test_unsupported_opencv_never_parses_a_model(tmp_path):
    with (
        patch("sanvic.nanodet.cv2.__version__", "4.9.0"),
        patch("sanvic.nanodet.cv2.dnn.readNetFromONNX") as parser,
    ):
        with pytest.raises(RuntimeError):
            NanoDetDetector(tmp_path / "missing.onnx")
    parser.assert_not_called()


def test_real_nanodet_opt_in_without_assuming_cartoon_accuracy():
    path = os.environ.get("SANVIC_TEST_NANODET")
    if not path:
        pytest.skip(
            "Set SANVIC_TEST_NANODET to the explicitly provisioned approved model"
        )
    detector = NanoDetDetector(path)
    assert detector.detect(np.zeros((360, 640, 3), dtype=np.uint8)) == ()
    result = detector.detect(stop_sign_frame())
    assert isinstance(result, tuple)
    assert all(0 <= d.class_id < 80 and 0.4 <= d.score <= 1 for d in result)



def _reference_selection(classes, logits, threshold, top_k):
    matrix = np.concatenate(classes)
    labels = np.argmax(matrix, axis=1)
    scores = matrix[np.arange(len(labels)), labels]
    candidates = np.flatnonzero(scores >= threshold)
    candidates = candidates[np.argsort(-scores[candidates], kind="stable")[:top_k]]
    return (candidates, labels[candidates], scores[candidates],
            np.concatenate(logits)[candidates].astype(np.float64))


@pytest.mark.parametrize("kind", ["empty", "sparse", "dense"])
@pytest.mark.parametrize("dtypes", [(np.float32,) * 3, (np.float16, np.float32, np.float64),
                                    (np.float64,) * 3])
@pytest.mark.parametrize("top_k", [1, 300, 1000])
def test_level_selection_matches_original_exactly(kind, dtypes, top_k):
    from sanvic.nanodet import _select_candidates

    rng = np.random.default_rng(30)
    sizes = (2704, 676, 169)
    classes = [rng.uniform(0, 1 if kind == "dense" else .3, (n, 80)).astype(dtype)
               for n, dtype in zip(sizes, dtypes)]
    logits = [rng.normal(size=(n, 32)).astype(dtype) for n, dtype in zip(sizes, dtypes)]
    if kind == "sparse":
        for cls in classes:
            cls[::200, 0] = .8
    for actual, expected in zip(_select_candidates(classes, logits, .4, top_k),
                                _reference_selection(classes, logits, .4, top_k)):
        assert actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual, expected)


def test_level_selection_preserves_global_ties_and_noncontiguous_inputs():
    from sanvic.nanodet import _select_candidates

    rng = np.random.default_rng(30)
    classes = [np.asfortranarray(np.full((n, 80), .5, dtype=np.float32))
               for n in (2704, 676, 169)]
    logits = [np.asfortranarray(rng.normal(size=(len(cls), 32)).astype(np.float32))
              for cls in classes]
    actual = _select_candidates(classes, logits, .5, 1000)
    expected = _reference_selection(classes, logits, .5, 1000)
    for x, y in zip(actual, expected):
        np.testing.assert_array_equal(x, y)
    np.testing.assert_array_equal(actual[0], np.arange(1000))


@pytest.mark.parametrize("mixed", [False, True])
def test_decode_selection_preserves_complete_detections(monkeypatch, mixed):
    rng = np.random.default_rng(147)
    out = tensors()
    for level in range(3):
        cls, box = out[2 * level:2 * level + 2]
        cls[0, ::7, level] = .8
        box[:] = rng.normal(size=box.shape)
    if mixed:
        out = [x.astype(dtype) for x, dtype in
               zip(out, (np.float16, np.float32, np.float32, np.float64, np.float64, np.float16))]
    original = [x.copy() for x in out]
    actual = decode(out, DetectionSettings(max_detections=300, pre_nms_top_k=300))
    monkeypatch.setattr("sanvic.nanodet._select_candidates", _reference_selection)
    expected = decode(out, DetectionSettings(max_detections=300, pre_nms_top_k=300))
    assert actual == expected and actual
    for x, y in zip(out, original):
        np.testing.assert_array_equal(x, y)


def test_dense_nanodet_decode_preserves_complete_detections(monkeypatch):
    rng = np.random.default_rng(42)
    out = tensors()
    for cls in out[::2]:
        cls[:] = rng.integers(0, 8, cls.shape) / 8
    before = [a.copy() for a in out]
    actual = decode(out)
    monkeypatch.setattr("sanvic.nanodet._stable_top_k",
                        lambda scores, indices, k: indices[
                            np.argsort(-scores[indices], kind="stable")[:k]])
    assert actual and actual == decode(out)
    for x, y in zip(out, before):
        np.testing.assert_array_equal(x, y)


@pytest.mark.parametrize("layout", ["contiguous", "reversed", "fortran", "readonly"])
def test_exact_canvas_avoids_resize_and_preserves_input(layout, monkeypatch):
    import cv2

    rng = np.random.default_rng(40)
    frame = rng.integers(0, 256, (416, 416, 3), dtype=np.uint8)
    if layout == "reversed":
        frame = frame[:, ::-1]
    elif layout == "fortran":
        frame = np.asfortranarray(frame)
    elif layout == "readonly":
        frame.setflags(write=False)
    before = frame.copy()
    canvas = cv2.resize(frame, (416, 416), interpolation=cv2.INTER_AREA)
    expected = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    expected -= np.asarray(MEAN, dtype=np.float32).reshape(1, 3, 1, 1)
    expected /= np.asarray(STD, dtype=np.float32).reshape(1, 3, 1, 1)
    def unexpected(*args, **kwargs):
        raise AssertionError("Already sized frames must not be resized")

    monkeypatch.setattr(cv2, "resize", unexpected)
    actual, geometry = prepare_input(frame)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(frame, before)
    assert geometry == (0, 0, 416, 416)


@pytest.mark.parametrize("n", [1, 50, 300, 1000])
@pytest.mark.parametrize("kind", ["uniform", "random", "extreme"])
def test_private_inplace_softmax_matches_previous_operations(n, kind):
    from sanvic.nanodet import _distribution_distances

    rng = np.random.default_rng(40)
    logits = rng.uniform(-5, 5, (n, 4, 8))
    if kind == "uniform":
        logits.fill(0)
    elif kind == "extreme":
        logits *= 2000
    reference = logits.copy()
    reference -= reference.max(axis=2, keepdims=True)
    probabilities = np.exp(reference)
    probabilities /= probabilities.sum(axis=2, keepdims=True)
    expected = probabilities @ np.arange(8, dtype=np.float64)
    actual = _distribution_distances(logits.copy())
    np.testing.assert_array_equal(actual, expected)


def test_softmax_decode_preserves_all_original_tensors():
    out = tensors()
    rng = np.random.default_rng(40)
    for level in range(3):
        out[2 * level][0, :30, 0] = 0.9
        out[2 * level + 1][0, :30] = rng.uniform(-100, 100, (30, 32))
    before = [a.copy() for a in out]
    decode(out)
    for actual, expected in zip(out, before):
        np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("shape", [(416, 208), (312, 416), (720, 1280), (1280, 720), (1, 5000)])
@pytest.mark.parametrize("layout", ["normal", "reversed", "fortran"])
def test_letterbox_direct_roi_matches_previous_path(shape, layout, monkeypatch):
    import cv2

    h, w = shape
    frame = np.random.default_rng(41).integers(0, 256, (h, w, 3), dtype=np.uint8)
    if layout == "reversed":
        frame = frame[:, ::-1]
    elif layout == "fortran":
        frame = np.asfortranarray(frame)
    before = frame.copy()
    if w >= h:
        rw, rh = 416, max(1, h * 416 // w)
    else:
        rh, rw = 416, max(1, w * 416 // h)
    top, left = (416 - rh) // 2, (416 - rw) // 2
    geometry = (top, left, rh, rw)
    resize = cv2.resize
    canvas = np.full((416, 416, 3), 0, dtype=np.uint8)
    canvas[top:top + rh, left:left + rw] = resize(
        frame, (rw, rh), interpolation=cv2.INTER_AREA
    )
    expected = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    expected -= np.asarray(MEAN, dtype=np.float32).reshape(1, 3, 1, 1)
    expected /= np.asarray(STD, dtype=np.float32).reshape(1, 3, 1, 1)
    calls = []

    def spy(src, size, **kwargs):
        calls.append(kwargs["dst"].shape)
        return resize(src, size, **kwargs)

    monkeypatch.setattr(cv2, "resize", spy)
    actual, transform = prepare_input(frame)
    assert transform == geometry
    assert calls == ([] if (rw, rh) == (w, h) else [(rh, rw, 3)])
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(frame, before)
