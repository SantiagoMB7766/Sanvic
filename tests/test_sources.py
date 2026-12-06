from unittest.mock import Mock, patch

import numpy as np
import pytest

from sanvic.sources import open_source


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


@pytest.mark.parametrize("seconds", [0, -1, float("nan"), float("inf")])
def test_invalid_duration(seconds):
    with pytest.raises(ValueError), open_source("synthetic", seconds):
        pass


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
