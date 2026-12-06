import json
import sys
from contextlib import contextmanager
from unittest.mock import patch

import numpy as np
import pytest

from sanvic.cli import main
from sanvic.sources import VideoSource
from sanvic.detection import Detection


def test_cli_report_contains_bounded_episode_metadata(monkeypatch, capsys, tmp_path):
    report = tmp_path / "metrics.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["sanvic", "--seconds", "24", "--max-episodes", "1", "--report", str(report)],
    )
    main()
    result = json.loads(capsys.readouterr().out)
    assert json.loads(report.read_text()) == result
    activity = result["visual_activity"]
    assert activity["classification"] is None
    assert activity["completed_episodes"] == 2
    assert activity["retained_episodes"] == activity["evicted_episodes"] == 1
    assert len(activity["episodes"]) == 1
    episode = activity["episodes"][0]
    assert 16 <= episode["interval"]["start"] < episode["interval"]["end"] < 24
    assert episode["end_reason"] == "quiet"
    assert str(tmp_path) not in report.read_text()
    assert result["input_frames"] == 600


def test_early_eof_closes_at_last_frame_and_releases_source(monkeypatch, capsys):
    released = []

    @contextmanager
    def early_source(source, seconds):
        try:
            data = [
                (index * 0.2, np.full((32, 32, 3), 255 * (index % 2), dtype=np.uint8))
                for index in range(4)
            ]
            yield VideoSource("local_file", iter(data))
        finally:
            released.append(True)

    monkeypatch.setattr(sys, "argv", ["sanvic", "--seconds", "60"])
    with patch("sanvic.cli.open_source", early_source):
        main()
    episode = json.loads(capsys.readouterr().out)["visual_activity"]["episodes"][0]
    assert episode["interval"] == {"start": 0.2, "end": pytest.approx(0.6)}
    assert episode["end_reason"] == "stream_end"
    assert released == [True]


@pytest.mark.parametrize("limit", ["0", "-1", "4097"])
def test_invalid_episode_limit_fails_before_capture(monkeypatch, capsys, limit):
    monkeypatch.setattr(sys, "argv", ["sanvic", "--max-episodes", limit])
    with patch("sanvic.cli.open_source") as open_source:
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 1
    open_source.assert_not_called()
    assert "--max-episodes" in capsys.readouterr().err


def test_default_run_never_loads_a_neural_model(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["sanvic", "--seconds", "1"])
    with patch("sanvic.cli.YoloXDetector") as detector:
        main()
    detector.assert_not_called()
    result = json.loads(capsys.readouterr().out)
    assert result["object_detection"] == {"enabled": False}
    assert result["environment"]["opencv_threads"] == 1
    assert result["engine_settings"]["width"] == 320


def test_detector_only_receives_selected_original_frames(monkeypatch, capsys):
    detector = MockDetector()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--seconds",
            "12",
            "--model",
            "test-only.onnx",
            "--detection-fps",
            "60",
            "--max-object-frames",
            "2",
        ],
    )
    with patch("sanvic.cli.YoloXDetector", return_value=detector):
        main()
    result = json.loads(capsys.readouterr().out)
    objects = result["object_detection"]
    assert 0 < detector.calls == result["sampled_frames"] < result["input_frames"]
    assert objects["frames_inferred"] == detector.calls
    assert objects["retained_frames"] == 2
    assert objects["evicted_frames"] == detector.calls - 2
    assert objects["detections_counted_across_frames"] == detector.calls
    assert result["visual_activity"]["classification"] is None
    assert "test-only.onnx" not in json.dumps(result)


def test_default_inference_budget_is_independent_of_jpeg_sampling(monkeypatch, capsys):
    detector = MockDetector()
    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--seconds", "12", "--model", "test-only.onnx"]
    )
    with patch("sanvic.cli.YoloXDetector", return_value=detector):
        main()
    result = json.loads(capsys.readouterr().out)
    objects = result["object_detection"]
    assert 0 < objects["frames_inferred"] <= 12 < result["sampled_frames"]
    assert (
        objects["frames_inferred"] + objects["rate_limited_selected_frames"]
        == result["sampled_frames"]
    )


class MockDetector:
    def __init__(self):
        self.calls = 0

    def detect(self, frame):
        assert frame.shape == (360, 640, 3)
        self.calls += 1
        return (Detection(0, "person", 0.8, (10, 10, 20, 20)),)

    def metadata(self):
        return {"model_id": "test_double", "score_calibrated": False}


@pytest.mark.parametrize(
    "arguments",
    [
        ["--model", "nonexistent-test.onnx"],
        ["--detection-threshold", "nan"],
        ["--detection-threshold", "0"],
        ["--max-detections", "301"],
        ["--max-object-frames", "0"],
        ["--opencv-threads", "0"],
        ["--opencv-threads", "65"],
        ["--detection-fps", "0"],
        ["--detection-fps", "nan"],
        ["--detection-fps", "61"],
    ],
)
def test_invalid_detection_configuration_never_opens_capture(
    monkeypatch, capsys, arguments
):
    monkeypatch.setattr(sys, "argv", ["sanvic", *arguments])
    with patch("sanvic.cli.open_source") as source:
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 1
    source.assert_not_called()
    assert "Sanvic:" in capsys.readouterr().err


def test_inference_failure_releases_capture_and_tracing(monkeypatch, capsys):
    from unittest.mock import Mock
    import tracemalloc

    cap = Mock()
    cap.isOpened.return_value = True
    cap.get.return_value = 25
    cap.read.return_value = (True, np.zeros((360, 640, 3), dtype=np.uint8))
    detector = Mock()
    detector.detect.side_effect = RuntimeError("simulated inference failure")
    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--source", "webcam", "--model", "test-only.onnx"]
    )
    with (
        patch("sanvic.cli.YoloXDetector", return_value=detector),
        patch("sanvic.sources.cv2.VideoCapture", return_value=cap),
    ):
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 1
    cap.release.assert_called_once()
    assert not tracemalloc.is_tracing()
    assert "simulated inference failure" in capsys.readouterr().err


def test_jsonl_export_is_complete_even_when_report_tail_is_truncated(
    monkeypatch, capsys, tmp_path
):
    from sanvic.object_dataset import FrameReader

    export = tmp_path / "inferences.jsonl"
    detector = MockDetector()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--seconds",
            "12",
            "--model",
            "test-only.onnx",
            "--max-object-frames",
            "1",
            "--objects-jsonl",
            str(export),
            "--session-id",
            "scene01",
        ],
    )
    with patch("sanvic.cli.YoloXDetector", return_value=detector):
        main()
    result = json.loads(capsys.readouterr().out)
    with export.open("rb") as handle:
        rows = list(FrameReader(handle, "predictions"))
    assert len(rows) == detector.calls == result["object_export"]["records"]
    assert len(rows) > result["object_detection"]["retained_frames"] == 1
    assert rows[0].frame_index == 0
    assert rows[-1].frame_index < result["input_frames"]
    assert rows[0].predicted[0].object.box.x1 == 10 / 640
    assert rows[0].predicted[0].object.box.y1 == 10 / 360
    assert str(tmp_path) not in export.read_text()
    assert "test-only.onnx" not in export.read_text()


def test_export_failure_does_not_publish_partial_file(monkeypatch, capsys, tmp_path):
    from unittest.mock import Mock

    target = tmp_path / "failed.jsonl"
    detector = Mock()
    detector.metadata.return_value = {}
    detector.detect.side_effect = RuntimeError("inference failed")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--seconds",
            "1",
            "--model",
            "test.onnx",
            "--objects-jsonl",
            str(target),
            "--session-id",
            "scene01",
        ],
    )
    with patch("sanvic.cli.YoloXDetector", return_value=detector):
        with pytest.raises(SystemExit):
            main()
    assert not target.exists()
    assert not list(tmp_path.iterdir())
    assert "inference failed" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        [],
        ["--model", "test.onnx"],
        ["--model", "test.onnx", "--session-id", "has spaces"],
    ],
)
def test_invalid_export_configuration_fails_before_capture(
    monkeypatch, capsys, tmp_path, extra
):
    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--objects-jsonl", str(tmp_path / "x.jsonl"), *extra]
    )
    with patch("sanvic.cli.open_source") as source:
        with pytest.raises(SystemExit):
            main()
    source.assert_not_called()
    assert "Sanvic:" in capsys.readouterr().err


def test_export_cannot_be_overwritten_by_metrics_report(monkeypatch, capsys, tmp_path):
    target = str(tmp_path / "same.jsonl")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--model",
            "test.onnx",
            "--session-id",
            "scene01",
            "--objects-jsonl",
            target,
            "--report",
            target,
        ],
    )
    with patch("sanvic.cli.YoloXDetector") as detector:
        with pytest.raises(SystemExit):
            main()
    detector.assert_not_called()
    assert not (tmp_path / "same.jsonl").exists()
    assert "different paths" in capsys.readouterr().err


def test_empty_source_does_not_publish_completed_export(monkeypatch, capsys, tmp_path):
    @contextmanager
    def empty_source(*args):
        yield VideoSource("local_file", iter(()))

    target = tmp_path / "empty.jsonl"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--model",
            "test.onnx",
            "--objects-jsonl",
            str(target),
            "--session-id",
            "scene01",
        ],
    )
    with (
        patch("sanvic.cli.YoloXDetector", return_value=MockDetector()),
        patch("sanvic.cli.open_source", empty_source),
    ):
        with pytest.raises(SystemExit):
            main()
    assert not target.exists()
    assert not list(tmp_path.iterdir())
    assert "No frames received" in capsys.readouterr().err


def test_empty_inference_is_exported_instead_of_being_treated_as_skipped(
    monkeypatch, capsys, tmp_path
):
    from sanvic.object_dataset import FrameReader

    export = tmp_path / "empty-detections.jsonl"
    detector = MockDetector()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--seconds",
            "1",
            "--model",
            "test.onnx",
            "--objects-jsonl",
            str(export),
            "--session-id",
            "scene01",
        ],
    )
    with (
        patch("sanvic.cli.YoloXDetector", return_value=detector),
        patch.object(detector, "detect", return_value=()),
    ):
        main()
    result = json.loads(capsys.readouterr().out)
    with export.open("rb") as handle:
        rows = list(FrameReader(handle, "predictions"))
    assert len(rows) == result["object_detection"]["frames_inferred"] == 1
    assert rows[0].predicted == ()
