"""Mathematical contracts and local-model boundary tests; no downloads."""

import hashlib
import math
import os
import weakref
from unittest.mock import Mock, patch

import numpy as np
import pytest

from sanvic.detection import (
    Detection,
    DetectionSession,
    DetectionSettings,
    YoloXDetector,
    _nms,
    decode_output,
    prepare_input,
)
from sanvic.synthetic import stop_sign_frame


def prediction_output():
    return np.zeros((1, 8400, 85), dtype=np.float32)


def add_box(output, index, box, class_id=0, score=0.9):
    """Independent inverse of the raw stride-8 cell geometry, for first-level rows."""
    x1, y1, x2, y2 = box
    output[0, index, :4] = (
        (x1 + x2) / 16 - index % 80,
        (y1 + y2) / 16 - index // 80,
        math.log((x2 - x1) / 8),
        math.log((y2 - y1) / 8),
    )
    output[0, index, 4] = 1
    output[0, index, 5 + class_id] = score


def decode(output, settings=None, frame_size=(640, 640), scales=(1, 1)):
    return decode_output(output, frame_size, scales, settings or DetectionSettings())


def test_rgb_order_letterbox_and_input_preservation():
    frame = np.full((40, 80, 3), [10, 20, 30], dtype=np.uint8)
    before = frame.copy()
    blob, scales = prepare_input(frame)
    assert blob.shape == (1, 3, 640, 640)
    assert blob.dtype == np.float32
    np.testing.assert_array_equal(blob[0, :, 0, 0], [30, 20, 10])
    np.testing.assert_array_equal(blob[0, :, 320, 0], [114, 114, 114])
    np.testing.assert_array_equal(frame, before)
    assert scales == (8, 8)


@pytest.mark.parametrize("shape", [(1, 5000, 3), (5000, 1, 3), (333, 701, 3)])
def test_preprocessing_extreme_aspects_are_bounded(shape):
    blob, scales = prepare_input(np.zeros(shape, dtype=np.uint8))
    assert blob.shape == (1, 3, 640, 640)
    assert all(math.isfinite(value) and value > 0 for value in scales)


@pytest.mark.parametrize(
    "frame",
    [
        None,
        np.zeros((0, 10, 3), dtype=np.uint8),
        np.zeros((10, 10)),
        np.zeros((10, 10, 4), dtype=np.uint8),
    ],
)
def test_preprocessing_rejects_bad_frames(frame):
    with pytest.raises(ValueError):
        prepare_input(frame)


def test_known_box_geometry_score_and_output_preservation():
    output = prediction_output()
    add_box(output, 0, (160, 80, 240, 120), class_id=16, score=0.8)
    output[0, 0, 4] = 0.5
    before = output.copy()
    result = decode(output, frame_size=(640, 1280), scales=(0.5, 0.5))
    assert len(result) == 1
    assert result[0].label == "dog"
    assert result[0].score == pytest.approx(0.4)
    assert result[0].box_xyxy == pytest.approx((320, 160, 480, 240))
    np.testing.assert_array_equal(output, before)


def test_other_feature_strides_are_decoded():
    output = prediction_output()
    for row, stride in [(6400, 16), (8000, 32)]:
        output[0, row, :4] = [
            100 / stride,
            100 / stride,
            math.log(20 / stride),
            math.log(20 / stride),
        ]
        output[0, row, 4] = 1
        output[0, row, 5 + row // 1000] = 0.9
    result = decode(output)
    assert len(result) == 2
    assert all(item.box_xyxy == pytest.approx((90, 90, 110, 110)) for item in result)


def test_nms_suppresses_same_class_but_keeps_other_class():
    output = prediction_output()
    add_box(output, 0, (10, 20, 100, 120), class_id=0, score=0.9)
    add_box(output, 1, (10, 20, 100, 120), class_id=0, score=0.8)
    add_box(output, 2, (10, 20, 100, 120), class_id=15, score=0.7)
    assert [item.label for item in decode(output)] == ["person", "cat"]


def test_nms_boundary_and_stable_score_ties():
    boxes = np.array([[0, 0, 2, 2], [0, 0, 1, 2]], dtype=float)
    assert _nms(boxes, np.array([0, 0]), 10, 0.5) == [0, 1]
    output = prediction_output()
    add_box(output, 0, (10, 10, 20, 20), class_id=16, score=0.9)
    add_box(output, 1, (30, 30, 40, 40), class_id=15, score=0.9)
    assert [item.class_id for item in decode(output)] == [16, 15]


def test_nms_mixed_classes_matches_independent_greedy_oracle():
    # Exact rational overlap on integer boxes; score order is the supplied order.
    from fractions import Fraction
    rng = np.random.default_rng(20261207)
    for class_count in (1, 2, 20, 80):
        for limit in (1, 12, 64):
            x = rng.integers(0, 80, size=(64, 2))
            sides = rng.integers(1, 45, size=(64, 2))
            boxes = np.column_stack((x, x + sides)).astype(np.float64)
            labels = rng.integers(0, class_count, size=64)
            def exact_iou(a, b):
                ax, ay, ar, ab = map(int, a)
                bx, by, br, bb = map(int, b)
                overlap = max(0, min(ar, br) - max(ax, bx)) * max(
                    0, min(ab, bb) - max(ay, by)
                )
                area = (ar - ax) * (ab - ay) + (br - bx) * (bb - by) - overlap
                return Fraction(overlap, area)

            expected = []
            for i, (box, label) in enumerate(zip(boxes, labels)):
                if all(label != labels[j] or exact_iou(box, boxes[j]) <= Fraction(1, 2)
                       for j in expected):
                    expected.append(i)
                if len(expected) == limit:
                    break
            assert _nms(boxes, labels, limit, 0.5) == expected


def test_pre_nms_and_detection_limits():
    output = prediction_output()
    for index, score in enumerate([0.7, 0.8, 0.9]):
        add_box(output, index, (index * 50, 0, index * 50 + 10, 10), score=score)
    result = decode(output, DetectionSettings(max_detections=2, pre_nms_top_k=2))
    assert len(result) == 2
    assert [item.score for item in result] == pytest.approx([0.9, 0.8])
    assert len(decode(output, DetectionSettings(max_detections=1))) == 1


def test_padding_and_degenerate_boxes_are_removed_after_clipping():
    output = prediction_output()
    add_box(output, 0, (10, 300, 30, 350))
    assert decode(output, frame_size=(200, 640)) == ()
    add_box(output, 0, (-20, 100, 30, 250))
    assert decode(output, frame_size=(200, 640))[0].box_xyxy == pytest.approx(
        (0, 100, 30, 200)
    )


def test_threshold_is_inclusive_and_empty_results_are_valid():
    output = prediction_output()
    assert decode(output) == ()
    add_box(output, 0, (10, 10, 20, 20), score=0.5)
    output[0, 0, 4] = 0.5
    assert len(decode(output, DetectionSettings(score_threshold=0.25))) == 1


@pytest.mark.parametrize(
    "output", [None, np.zeros((1, 84, 8400)), np.zeros((1, 8400, 85), dtype=int)]
)
def test_wrong_output_format_is_rejected(output):
    with pytest.raises(ValueError):
        decode(output)


@pytest.mark.parametrize(
    "column,value", [(0, float("nan")), (2, float("inf")), (4, -1), (6, 1.1)]
)
def test_nonfinite_or_invalid_scores_fail_loudly(column, value):
    output = prediction_output()
    output[0, 0, column] = value
    with pytest.raises(ValueError):
        decode(output)


@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64])
def test_score_range_includes_last_unranked_cell_and_strided_views(dtype):
    output = np.zeros((1, 8400, 170), dtype=dtype)[:, ::-1, ::2]
    output[0, :, :4] = -2  # Geometry is not a probability.
    output[0, -1, -1] = 1
    assert decode(output) == ()
    for column, value in ((4, np.nextafter(dtype(0), dtype(-1))),
                          (-1, np.nextafter(dtype(1), dtype(2)))):
        output[0, -1, column] = value
        with pytest.raises(ValueError, match="objectness"):
            decode(output)
        output[0, -1, column] = 0
    output[0, -1, -1] = np.nan
    with pytest.raises(ValueError, match="finite"):
        decode(output)


def test_unbounded_geometry_is_rejected_before_exponentiation():
    output = prediction_output()
    add_box(output, 0, (10, 10, 20, 20))
    output[0, 0, 2] = 1000
    with pytest.raises(ValueError):
        decode(output)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"score_threshold": 0},
        {"score_threshold": float("nan")},
        {"nms_iou": 0},
        {"nms_iou": float("inf")},
        {"max_detections": 0},
        {"max_detections": 301},
        {"max_detections": True},
        {"pre_nms_top_k": 1001},
        {"pre_nms_top_k": 1.5},
    ],
)
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        DetectionSettings(**kwargs)


def test_missing_or_unverified_model_never_reaches_native_parser(tmp_path):
    path = tmp_path / "unverified.onnx"
    with patch("sanvic.detection.cv2.dnn.readNetFromONNX") as parser:
        with pytest.raises(ValueError):
            YoloXDetector(path)
        path.write_bytes(b"not an approved model")
        with pytest.raises(ValueError):
            YoloXDetector(path)
    parser.assert_not_called()


def test_same_size_wrong_digest_is_rejected(tmp_path, monkeypatch):
    payload = b"expected-test-model"
    monkeypatch.setattr("sanvic.detection.MODEL_SIZE_BYTES", len(payload))
    monkeypatch.setattr(
        "sanvic.detection.MODEL_SHA256", hashlib.sha256(payload).hexdigest()
    )
    path = tmp_path / "model.onnx"
    path.write_bytes(b"x" * len(payload))
    with patch("sanvic.detection.cv2.dnn.readNetFromONNX") as parser:
        with pytest.raises(ValueError):
            YoloXDetector(path)
    parser.assert_not_called()


def test_native_parser_receives_verified_bytes_not_a_reopened_path(
    tmp_path, monkeypatch
):
    payload = b"fake-model-for-backend-contract"
    monkeypatch.setattr("sanvic.detection.MODEL_SIZE_BYTES", len(payload))
    monkeypatch.setattr(
        "sanvic.detection.MODEL_SHA256", hashlib.sha256(payload).hexdigest()
    )
    path = tmp_path / "model.onnx"
    path.write_bytes(payload)
    net = Mock()
    net.forward.return_value = prediction_output()
    with patch("sanvic.detection.cv2.dnn.readNetFromONNX", return_value=net) as parser:
        detector = YoloXDetector(path)
        assert parser.call_args.args[0].tobytes() == payload
    assert detector.detect(np.zeros((10, 10, 3), dtype=np.uint8)) == ()
    net.setPreferableBackend.assert_called_once()
    net.setPreferableTarget.assert_called_once()
    assert str(path) not in str(detector.metadata())


class FakeDetector:
    def __init__(self):
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        return (Detection(0, "person", 0.8, (1, 1, 2, 2)),)

    def metadata(self):
        return {"model_id": "synthetic_test_double", "score_calibrated": False}


def test_observation_tail_is_bounded_and_does_not_retain_images():
    detector = FakeDetector()
    session = DetectionSession(detector, max_frames=2)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    reference = weakref.ref(frame)
    for index in range(1000):
        session.observe(frame, index)
    del frame
    assert reference() is None
    summary = session.summary()
    assert (
        summary["frames_inferred"]
        == summary["detections_counted_across_frames"]
        == 1000
    )
    assert summary["retained_frames"] == 2
    assert summary["evicted_frames"] == 998
    assert [item["timestamp"] for item in summary["observations"]] == [998, 999]


@pytest.mark.parametrize("capacity", [0, -1, True, 1.5, 4097])
def test_invalid_retention(capacity):
    with pytest.raises(ValueError):
        DetectionSession(FakeDetector(), capacity)


def test_invalid_time_and_detector_failure_preserve_observation_state():
    detector = FakeDetector()
    session = DetectionSession(detector)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    for now in [-1, float("nan"), float("inf")]:
        with pytest.raises(ValueError):
            session.observe(frame, now)
    assert detector.calls == 0
    with patch.object(detector, "detect", side_effect=RuntimeError("test failure")):
        with pytest.raises(RuntimeError):
            session.observe(frame, 10)
    assert session.summary()["frames_inferred"] == 0
    session.observe(frame, 0)
    with pytest.raises(ValueError):
        session.observe(frame, -0.5)
    assert session.summary()["frames_inferred"] == 1


@pytest.mark.parametrize("fps", [0, -1, float("nan"), float("inf"), 61])
def test_invalid_inference_rate(fps):
    with pytest.raises(ValueError):
        DetectionSession(FakeDetector(), max_fps=fps)


def test_inference_rate_budget_and_empty_frame_distinction():
    detector = FakeDetector()
    session = DetectionSession(detector, max_fps=2)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    for now in [0, 0.1, 0.2, 0.5, 0.6, 1]:
        session.observe(frame, now)
    assert detector.calls == 3
    assert session.summary()["rate_limited_selected_frames"] == 3
    with patch.object(detector, "detect", return_value=()):
        assert session.observe(frame, 1.5) == ()
    assert session.observe(frame, 1.6) is None


def test_rate_limited_observations_still_enforce_monotonic_time():
    session = DetectionSession(FakeDetector(), max_fps=1)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    session.observe(frame, 0)
    assert session.observe(frame, 0.5) is None
    with pytest.raises(ValueError):
        session.observe(frame, 0.25)


def test_stop_sign_fixture_is_deterministic_bgr_and_has_no_shared_mutation():
    first, second = stop_sign_frame(), stop_sign_frame()
    assert first.shape == (640, 640, 3)
    assert first.dtype == np.uint8
    np.testing.assert_array_equal(first, second)
    first[:] = 0
    assert second.max() > 0


def test_real_model_opt_in():
    path = os.environ.get("SANVIC_TEST_MODEL")
    if not path:
        pytest.skip(
            "Set SANVIC_TEST_MODEL to an explicitly provisioned approved local model"
        )
    detector = YoloXDetector(path)
    result = detector.detect(np.zeros((360, 640, 3), dtype=np.uint8))
    assert result == ()
    assert any(item.class_id == 11 for item in detector.detect(stop_sign_frame()))


@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64])
@pytest.mark.parametrize("size", [0, 100, 2047, 2048, 3549, 8400])
@pytest.mark.parametrize("top_k", [1, 50, 300, 1000])
def test_stable_partial_ranking_matches_full_sort(dtype, size, top_k):
    from sanvic.detection import _stable_top_k

    rng = np.random.default_rng(20261209)
    for kind in ("random", "ties", "equal"):
        values = (rng.random(size) if kind == "random" else
                  rng.integers(0, 8, size) / 8 if kind == "ties" else
                  np.full(size, .5))
        scores = np.asarray(values, dtype=dtype)
        before = scores.copy()
        for indices in (np.arange(size), np.flatnonzero(scores >= .4)):
            expected = indices[np.argsort(-scores[indices], kind="stable")[:top_k]]
            actual = _stable_top_k(scores, indices, top_k)
            np.testing.assert_array_equal(actual, expected)
        np.testing.assert_array_equal(scores, before)


def test_dense_yolox_decode_preserves_complete_detections(monkeypatch):
    rng = np.random.default_rng(42)
    output = prediction_output()
    output[0, :, 4] = 1
    output[0, :, 5:] = rng.integers(0, 8, (8400, 80)) / 8
    output[0, :, 2:4] = 1
    before = output.copy()
    actual = decode(output)
    monkeypatch.setattr("sanvic.detection._stable_top_k",
                        lambda scores, indices, k: indices[
                            np.argsort(-scores[indices], kind="stable")[:k]])
    assert actual and actual == decode(output)
    np.testing.assert_array_equal(output, before)


def test_equal_dense_scores_skip_partition(monkeypatch):
    from sanvic.detection import _stable_top_k

    def unexpected(*args, **kwargs):
        raise AssertionError("Equal scores require neither partition nor sorting")

    monkeypatch.setattr("sanvic.detection.np.partition", unexpected)
    monkeypatch.setattr("sanvic.detection.np.argsort", unexpected)
    scores = np.full(8400, .5, dtype=np.float32)
    indices = np.arange(0, len(scores), 2)
    np.testing.assert_array_equal(_stable_top_k(scores, indices, 300), indices[:300])


@pytest.mark.parametrize("layout", ["contiguous", "reversed", "fortran", "readonly"])
def test_exact_canvas_avoids_resize_and_preserves_input(layout, monkeypatch):
    import cv2

    rng = np.random.default_rng(40)
    frame = rng.integers(0, 256, (640, 640, 3), dtype=np.uint8)
    if layout == "reversed":
        frame = frame[:, ::-1]
    elif layout == "fortran":
        frame = np.asfortranarray(frame)
    elif layout == "readonly":
        frame.setflags(write=False)
    before = frame.copy()
    canvas = cv2.resize(frame, (640, 640), interpolation=cv2.INTER_LINEAR)
    expected = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    def unexpected(*args, **kwargs):
        raise AssertionError("Already sized frames must not be resized")

    monkeypatch.setattr(cv2, "resize", unexpected)
    actual, geometry = prepare_input(frame)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(frame, before)
    assert geometry == (1.0, 1.0)


@pytest.mark.parametrize("shape", [(640, 320), (480, 640), (720, 1280), (1280, 720), (1, 5000)])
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
    ratio = min(640 / w, 640 / h)
    rw, rh = max(1, int(w * ratio)), max(1, int(h * ratio))
    top = left = 0
    geometry = (rw / w, rh / h)
    resize = cv2.resize
    canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
    canvas[top:top + rh, left:left + rw] = resize(
        frame, (rw, rh), interpolation=cv2.INTER_LINEAR
    )
    expected = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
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


@pytest.mark.parametrize("name", ["score_threshold", "nms_iou"])
@pytest.mark.parametrize("value", [True, False, "0.5", None, 10**400])
def test_detector_settings_reject_non_numeric_or_unrepresentable(name, value):
    with pytest.raises(ValueError):
        DetectionSettings(**{name: value})


@pytest.mark.parametrize("value", [True, False, "1", None, 10**400])
def test_session_rejects_non_numeric_or_unrepresentable_fps(value):
    with pytest.raises(ValueError):
        DetectionSession(FakeDetector(), max_fps=value)


@pytest.mark.parametrize("value", [True, False, "2", None, 10**400])
def test_session_rejects_invalid_time_without_mutating_state(value):
    detector = FakeDetector()
    session = DetectionSession(detector)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    session.observe(frame, 0)
    before = session.summary()
    with pytest.raises(ValueError):
        session.observe(frame, value)
    assert session.summary() == before
    assert detector.calls == 1
    assert session.observe(frame, 1) is not None
    assert detector.calls == 2
