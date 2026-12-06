from unittest.mock import Mock, patch
import math

import numpy as np
import pytest

from sanvic.sources import open_source, validate_source
from sanvic.synthetic import frames, stop_sign_frames


def test_synthetic_source():
    with open_source("synthetic", 1) as source:
        assert source.kind == "synthetic"
        timestamps = [t for t, _ in source.frames]
    assert len(timestamps) == 25
    assert timestamps == sorted(timestamps)


def test_stop_sign_source_is_local_deterministic_and_duration_bounded():
    with open_source("synthetic_stop_sign", 0.1) as source:
        frames = list(source.frames)
        assert source.kind == "synthetic_stop_sign"
    assert [time for time, _ in frames] == [0, 0.04, 0.08]
    frames[0][1][:] = 0
    assert frames[1][1].max() > 0


@pytest.mark.parametrize("seconds", [0, -1, True, float("nan"), float("inf"), 1e308, 10**400])
def test_invalid_duration(seconds):
    with pytest.raises(ValueError), open_source("synthetic", seconds):
        pass


@pytest.mark.parametrize("generate", [frames, stop_sign_frames])
@pytest.mark.parametrize("seconds,fps", [(0, 25), (-1, 25), (True, 25), (1e308, 25),
    (float("nan"), 25), (1, 0), (1, -1), (1, True), (1, 2.5)])
def test_synthetic_generators_reject_invalid_configuration_before_drawing(generate, seconds, fps):
    with patch("sanvic.synthetic.stop_sign_frame") as drawing:
        with pytest.raises(ValueError):
            next(generate(seconds, fps))
    drawing.assert_not_called()


def test_preflight_does_not_open_capture_and_open_rechecks_local_file(tmp_path):
    path = tmp_path / "source.mp4"
    path.touch()
    with patch("sanvic.sources.cv2.VideoCapture") as capture:
        validate_source(str(path), 1)
        path.unlink()
        with pytest.raises(ValueError), open_source(str(path), 1):
            pass
    capture.assert_not_called()


@pytest.mark.parametrize("generate", [frames, stop_sign_frames])
@pytest.mark.parametrize("fps,index", [(3, 1), (7, 3), (25, 35), (30, 11), (60, 11)])
def test_synthetic_endpoint_rounding_keeps_every_timestamp_before_duration(generate, fps, index):
    endpoint = index / fps
    for seconds in (math.nextafter(endpoint, 0), endpoint, math.nextafter(endpoint, math.inf)):
        expected = [i / fps for i in range(index + 2) if i / fps < seconds]
        assert [t for t, _ in generate(seconds, fps)] == expected


@pytest.mark.parametrize("source", ["synthetic", "synthetic_stop_sign", "synthetic_object_brief"])
def test_sources_preserve_last_frame_when_duration_times_fps_rounds_down(source):
    seconds = math.nextafter(35 / 25, math.inf)
    assert seconds * 25 == 35
    with open_source(source, seconds) as stream:
        assert [t for t, _ in stream.frames] == [i / 25 for i in range(36)]


def test_missing_local_file(tmp_path):
    with pytest.raises(ValueError), open_source(str(tmp_path / "missing.mp4"), 1):
        pass


def test_file_capture_and_release(tmp_path):
    path = tmp_path / "test.mp4"
    path.touch()
    cap = Mock()
    cap.isOpened.return_value = True
    cap.get.return_value = 10
    cap.read.side_effect = [(True, np.zeros((2, 2, 3), dtype=np.uint8)), (False, None)]
    with patch("sanvic.sources.cv2.VideoCapture", return_value=cap):
        with open_source(str(path), 1) as source:
            assert source.kind == "local_file"
            assert [t for t, _ in source.frames] == [0.0]
    cap.release.assert_called_once()


def test_failed_capture_is_released():
    cap = Mock()
    cap.isOpened.return_value = False
    with patch("sanvic.sources.cv2.VideoCapture", return_value=cap):
        with pytest.raises(RuntimeError), open_source("webcam", 1):
            pass
    cap.release.assert_called_once()


def test_release_on_consumer_error():
    cap = Mock()
    cap.isOpened.return_value = True
    with patch("sanvic.sources.cv2.VideoCapture", return_value=cap):
        with pytest.raises(RuntimeError), open_source("webcam", 1):
            raise RuntimeError("simulated consumer error")
    cap.release.assert_called_once()


@pytest.mark.parametrize(
    "source", ["synthetic", "synthetic_stop_sign", "synthetic_object_static"]
)
@pytest.mark.parametrize(
    "seconds,expected", [(0.001, 1), (0.1, 3), (0.28, 7), (0.08, 2), (1, 25)]
)
def test_synthetic_sources_include_every_timestamp_strictly_before_duration(
    source, seconds, expected
):
    with open_source(source, seconds) as stream:
        timestamps = [t for t, _ in stream.frames]
    assert timestamps == [i / 25 for i in range(expected)]
    assert all(0 <= t < seconds for t in timestamps)
