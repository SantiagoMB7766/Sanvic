import json
import sys
from contextlib import contextmanager
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from sanvic.cli import main
from sanvic.sources import VideoSource
from sanvic.detection import Detection


def test_nanodet_selection_is_explicit_and_never_uses_yolox(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        ["sanvic", "--detector", "nanodet", "--model", "test.onnx", "--seconds", ".04"],
    )
    with (
        patch("sanvic.cli.NanoDetDetector", return_value=MockDetector()) as nano,
        patch("sanvic.cli.YoloXDetector") as yolox,
    ):
        main()
    nano.assert_called_once()
    yolox.assert_not_called()
    assert (
        json.loads(capsys.readouterr().out)["object_detection"]["frames_inferred"] == 1
    )


def test_alternative_detector_requires_model_before_capture(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["sanvic", "--detector", "nanodet"])
    with (
        patch("sanvic.cli.NanoDetDetector") as nano,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit):
            main()
    nano.assert_not_called()
    source.assert_not_called()
    assert capsys.readouterr().out == ""


def test_opt_in_motion_controls_are_reported_consistently(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--seconds",
            ".04",
            "--compensate-lighting",
            "--motion-max-gap",
            ".5",
        ],
    )
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["engine_settings"]["compensate_illumination"] is True
    assert result["engine_settings"]["max_gap_seconds"] == 0.5
    assert result["visual_activity"]["settings"]["max_gap_seconds"] == 0.5


@pytest.mark.parametrize("gap", ["0", "nan", "inf", "3601"])
def test_invalid_motion_gap_rejected_before_model_and_capture(monkeypatch, capsys, gap):
    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--model", "test.onnx", "--motion-max-gap", gap]
    )
    with (
        patch("sanvic.cli.YoloXDetector") as model,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit):
            main()
    model.assert_not_called()
    source.assert_not_called()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "arguments",
    [
        ["--seconds", "0"],
        ["--seconds", "nan"],
        ["--seconds", "inf"],
        ["--seconds", "1e308"],
        ["--source", "missing-source.mp4"],
        ["--source", "synthetic_object_brief", "--seconds", "121"],
    ],
)
def test_invalid_source_fails_before_model_loading(monkeypatch, capsys, arguments):
    monkeypatch.setattr(sys, "argv", ["sanvic", "--model", "test.onnx", *arguments])
    with (
        patch("sanvic.cli.YoloXDetector") as model,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit):
            main()
    model.assert_not_called()
    source.assert_not_called()
    assert capsys.readouterr().out == ""


def test_invalid_export_parent_fails_before_model_loading(
    monkeypatch, capsys, tmp_path
):
    target = tmp_path / "missing" / "objects.jsonl"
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
            "s01",
        ],
    )
    with (
        patch("sanvic.cli.YoloXDetector") as model,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit):
            main()
    model.assert_not_called()
    source.assert_not_called()
    assert capsys.readouterr().out == ""
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("caller_trace", [False, True])
@pytest.mark.parametrize("processing_failure", [False, True])
def test_preview_cleanup_failure_always_cleans_owned_trace_and_preserves_primary_error(
    monkeypatch, capsys, tmp_path, caller_trace, processing_failure
):
    import cv2
    import tracemalloc

    target = tmp_path / "report.json"
    released = []

    @contextmanager
    def source(*args):
        try:
            yield VideoSource(
                "test", iter([(0, np.zeros((10, 10, 3), dtype=np.uint8))])
            )
        finally:
            released.append(True)

    monkeypatch.setattr(sys, "argv", ["sanvic", "--preview", "--report", str(target)])
    if caller_trace:
        tracemalloc.start()
    try:
        with (
            patch("sanvic.cli.open_source", source),
            patch(
                "sanvic.cli.cv2.imshow",
                side_effect=RuntimeError("primary failure")
                if processing_failure
                else None,
            ),
            patch("sanvic.cli.cv2.waitKey", return_value=ord("q")),
            patch(
                "sanvic.cli.cv2.destroyAllWindows",
                side_effect=cv2.error("cleanup failure"),
            ),
        ):
            with pytest.raises(SystemExit):
                main()
        assert tracemalloc.is_tracing() is caller_trace
    finally:
        if not caller_trace and tracemalloc.is_tracing():
            tracemalloc.stop()
        if caller_trace:
            tracemalloc.stop()
    captured = capsys.readouterr()
    assert (
        "primary failure" if processing_failure else "cleanup failure"
    ) in captured.err
    assert captured.out == ""
    assert released == [True]
    assert not list(tmp_path.iterdir())


def test_dangling_report_symlink_rejected_before_work(monkeypatch, capsys, tmp_path):
    target = tmp_path / "report.json"
    try:
        target.symlink_to(tmp_path / "absent.json")
    except OSError:
        pytest.skip("Symlink creation unavailable on this platform")
    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--model", "test.onnx", "--report", str(target)]
    )
    with (
        patch("sanvic.cli.YoloXDetector") as model,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit):
            main()
    model.assert_not_called()
    source.assert_not_called()
    assert target.is_symlink()
    assert set(tmp_path.iterdir()) == {target}
    assert capsys.readouterr().out == ""


def test_preview_cleanup_failure_is_reported_inside_callers_exception_handler(
    monkeypatch, capsys
):
    import cv2
    import tracemalloc

    monkeypatch.setattr(sys, "argv", ["sanvic", "--preview", "--seconds", "0.04"])
    with (
        patch("sanvic.cli.cv2.imshow"),
        patch("sanvic.cli.cv2.waitKey", return_value=ord("q")),
        patch(
            "sanvic.cli.cv2.destroyAllWindows", side_effect=cv2.error("cleanup failure")
        ),
    ):
        try:
            raise LookupError("caller's earlier error")
        except LookupError:
            with pytest.raises(SystemExit):
                main()
    assert not tracemalloc.is_tracing()
    assert "cleanup failure" in capsys.readouterr().err


def test_model_loading_failure_removes_reserved_outputs(monkeypatch, capsys, tmp_path):
    report, export = tmp_path / "report.json", tmp_path / "objects.jsonl"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--model",
            "test.onnx",
            "--objects-jsonl",
            str(export),
            "--session-id",
            "s01",
            "--report",
            str(report),
        ],
    )
    with patch("sanvic.cli.YoloXDetector", side_effect=RuntimeError("load failed")):
        with pytest.raises(SystemExit):
            main()
    assert not list(tmp_path.iterdir())
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("filename", ["metrics.json", "source.mp4", "model.onnx"])
def test_existing_report_is_never_overwritten_and_work_does_not_start(
    monkeypatch, capsys, tmp_path, filename
):
    target = tmp_path / filename
    target.write_bytes(b"existing evidence")
    monkeypatch.setattr(sys, "argv", ["sanvic", "--report", str(target)])
    with (
        patch("sanvic.cli.YoloXDetector") as detector,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 1
    detector.assert_not_called()
    source.assert_not_called()
    assert target.read_bytes() == b"existing evidence"
    assert capsys.readouterr().out == ""
    assert set(tmp_path.iterdir()) == {target}


def test_invalid_report_parent_fails_before_capture(monkeypatch, capsys, tmp_path):
    target = tmp_path / "missing" / "report.json"
    monkeypatch.setattr(sys, "argv", ["sanvic", "--report", str(target)])
    with patch("sanvic.cli.open_source") as source:
        with pytest.raises(SystemExit):
            main()
    source.assert_not_called()
    assert capsys.readouterr().out == ""
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("failure", ["finish", "serialization"])
def test_late_failure_rolls_back_metrics_and_completed_inference_export(
    monkeypatch, capsys, tmp_path, failure
):
    report, export = tmp_path / "report.json", tmp_path / "objects.jsonl"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--seconds",
            "0.04",
            "--model",
            "test.onnx",
            "--objects-jsonl",
            str(export),
            "--session-id",
            "s01",
            "--report",
            str(report),
        ],
    )
    target = (
        "sanvic.cli.EpisodeSegmenter.finish"
        if failure == "finish"
        else "sanvic.cli.Engine.stats"
    )
    options = (
        {"side_effect": RuntimeError("late failure")}
        if failure == "finish"
        else {"return_value": {"bad": float("nan")}}
    )
    with (
        patch("sanvic.cli.YoloXDetector", return_value=MockDetector()),
        patch(target, **options),
    ):
        with pytest.raises(SystemExit):
            main()
    assert capsys.readouterr().out == ""
    assert not list(tmp_path.iterdir())


def test_report_publication_race_preserves_other_writer_and_prints_no_success(
    monkeypatch, capsys, tmp_path
):
    import os

    target = tmp_path / "report.json"
    link = os.link

    def race(source, destination):
        target.write_text("concurrent evidence")
        link(source, destination)

    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--seconds", "0.04", "--report", str(target)]
    )
    with patch("sanvic.object_dataset.os.link", side_effect=race):
        with pytest.raises(SystemExit):
            main()
    assert target.read_text() == "concurrent evidence"
    assert capsys.readouterr().out == ""
    assert set(tmp_path.iterdir()) == {target}


@pytest.mark.parametrize("failure", [False, True])
def test_callers_tracemalloc_session_is_preserved_and_memory_scope_is_declared(
    monkeypatch, capsys, failure
):
    import tracemalloc

    args = ["sanvic", "--seconds", "0.04"] + (
        ["--source", "nonexistent-video"] if failure else []
    )
    monkeypatch.setattr(sys, "argv", args)
    tracemalloc.start()
    try:
        if failure:
            with pytest.raises(SystemExit):
                main()
            assert capsys.readouterr().out == ""
        else:
            main()
            assert (
                json.loads(capsys.readouterr().out)["python_trace_scope"]
                == "caller_trace"
            )
        assert tracemalloc.is_tracing()
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize(
    "extra", [[], ["--model", "test.onnx", "--detection-fps", "6"]]
)
def test_invalid_burst_configuration_fails_before_model_or_capture(
    monkeypatch, capsys, extra
):
    monkeypatch.setattr(sys, "argv", ["sanvic", "--detection-burst", *extra])
    with (
        patch("sanvic.cli.YoloXDetector") as model,
        patch("sanvic.cli.open_source") as source,
    ):
        with pytest.raises(SystemExit):
            main()
    model.assert_not_called()
    source.assert_not_called()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("fail_burst", [False, True])
def test_burst_infers_unselected_original_frame_and_preserves_complete_export(
    monkeypatch, capsys, tmp_path, fail_burst
):
    from sanvic.object_dataset import FrameReader

    observations, released = [], []

    class Detector(MockDetector):
        def detect(self, frame):
            observations.append(float(frame.mean()))
            if fail_burst and frame.max() > 0:
                raise RuntimeError("failed burst inference")
            return super().detect(frame)

    @contextmanager
    def source(*args):
        try:
            yield VideoSource(
                "test_double",
                iter(
                    [
                        (0, np.zeros((360, 640, 3), dtype=np.uint8)),
                        (0.52, np.zeros((360, 640, 3), dtype=np.uint8)),
                        (0.56, np.full((360, 640, 3), 255, dtype=np.uint8)),
                    ]
                ),
            )
        finally:
            released.append(True)

    export, report = tmp_path / "objects.jsonl", tmp_path / "metrics.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sanvic",
            "--model",
            "test.onnx",
            "--detection-burst",
            "--objects-jsonl",
            str(export),
            "--session-id",
            "scene",
            "--report",
            str(report),
        ],
    )
    with (
        patch("sanvic.cli.YoloXDetector", return_value=Detector()),
        patch("sanvic.cli.open_source", source),
    ):
        if fail_burst:
            with pytest.raises(SystemExit):
                main()
            assert capsys.readouterr().out == ""
            assert not list(tmp_path.iterdir())
        else:
            main()
            result = json.loads(capsys.readouterr().out)
            with export.open("rb") as handle:
                frames = list(FrameReader(handle, "predictions"))
            assert [f.frame_index for f in frames] == [0, 2]
            assert (
                result["sampled_frames"]
                == result["object_detection"]["frames_inferred"]
                == 2
            )
            assert result["object_detection"]["max_inference_fps"] == 5
            policy = result["inference_policy"]
            assert policy["settings"]["baseline_fps"] == 1
            assert policy["counters"]["admissions"] == 2
            assert policy["counters"]["burst_admissions"] == 1
    assert observations == [0, 255]
    assert released == [True]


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
    environment = result["environment"]
    assert environment["opencv_threads_requested"] == 1
    assert environment["opencv_threads_reported"] == cv2.getNumThreads()
    assert environment["opencv_threads"] == environment["opencv_threads_reported"]
    assert result["engine_settings"]["width"] == 320
    resources = result["resources"]
    assert resources["peak_input_frame_bytes"] > 0
    assert 0 < resources["frame_processing_mean_wall_seconds"] <= resources["frame_processing_max_wall_seconds"]
    before = resources["process_peak_rss_bytes_before_run"]
    after = resources["process_peak_rss_bytes"]
    assert (before is None and after is None) or 0 < before <= after


@pytest.mark.parametrize("requested,reported", [(1, 8), (3, 3)])
def test_opencv_thread_request_and_report_are_independent(
    monkeypatch, capsys, requested, reported
):
    monkeypatch.setattr(
        sys, "argv", ["sanvic", "--seconds", "0.1", "--opencv-threads", str(requested)]
    )
    with (
        patch("sanvic.cli.cv2.setNumThreads") as configure,
        patch("sanvic.cli.cv2.getNumThreads", return_value=reported),
    ):
        main()
    configure.assert_called_once_with(requested)
    environment = json.loads(capsys.readouterr().out)["environment"]
    assert environment["opencv_threads_requested"] == requested
    assert environment["opencv_threads_reported"] == reported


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


def test_preview_holding_does_not_change_forward_count_exports_or_object_metrics(
    monkeypatch, tmp_path, capsys
):
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    results, exports, displayed = {}, {}, {}

    @contextmanager
    def source(*args):
        yield VideoSource('test', iter((i / 10, frame) for i in range(20)))

    class Detector(MockDetector):
        def detect(self, image):
            self.calls += 1
            return (Detection(0, 'person', .8, (10, 10, 20, 20)),) if self.calls == 1 else ()

    for mode in ('headless', 'fresh_only', 'held', 'contours'):
        detector = Detector()
        shown = []
        path = tmp_path / f'{mode}.jsonl'
        argv = ['sanvic', '--model', 'test.onnx', '--objects-jsonl', str(path),
                '--session-id', 'scene']
        if mode != 'headless':
            argv += ['--preview', '--preview-hold-seconds', '0' if mode == 'fresh_only' else '1.5']
        if mode == 'contours':
            argv += ['--preview-contours']
        monkeypatch.setattr(sys, 'argv', argv)
        with (
            patch('sanvic.cli.open_source', source),
            patch('sanvic.cli.YoloXDetector', return_value=detector),
            patch('sanvic.cli.draw_overlay', side_effect=lambda image, state, **kw: shown.append((state, kw))),
            patch('sanvic.cli.cv2.imshow'),
            patch('sanvic.cli.cv2.waitKey', return_value=-1),
            patch('sanvic.cli.cv2.destroyAllWindows'),
        ):
            main()
        result = json.loads(capsys.readouterr().out)
        assert detector.calls == result['object_detection']['frames_inferred'] == 2
        assert result['object_export']['records'] == 2
        results[mode] = result['object_detection']
        exports[mode] = path.read_bytes()
        displayed[mode] = shown
    assert exports['contours'] == exports['held'] == exports['fresh_only'] == exports['headless']
    for key in ('frames_inferred', 'detections_counted_across_frames', 'observations',
                'retained_frames', 'evicted_frames', 'rate_limited_selected_frames'):
        assert results['contours'][key] == results['held'][key] == results['fresh_only'][key] == results['headless'][key]
    assert [len(s.detections) for s, _ in displayed['held']] == [1] * 10 + [0] * 10
    assert [len(s.detections) for s, _ in displayed['fresh_only']] == [1] + [0] * 19
    assert [len(s.detections) for s, _ in displayed['contours']] == [1] * 10 + [0] * 10
    assert all(kw["contours"] is True for _, kw in displayed['contours'])
    assert all(kw["contour_cache"] is not None for _, kw in displayed['contours'])
    assert len({id(kw["contour_cache"]) for _, kw in displayed['contours']}) == 1
    assert all(not kw for _, kw in displayed['held'] + displayed['fresh_only'])
    assert displayed['headless'] == []


@pytest.mark.parametrize('hold', ['-1', 'nan', 'inf', '5.01'])
def test_invalid_preview_hold_rejected_before_capture_or_model(monkeypatch, hold):
    monkeypatch.setattr(sys, 'argv', ['sanvic', '--model', 'test.onnx', '--preview-hold-seconds', hold])
    with patch('sanvic.cli.open_source') as source, patch('sanvic.cli.YoloXDetector') as model:
        with pytest.raises(SystemExit) as failure:
            main()
    assert failure.value.code == 1
    source.assert_not_called()
    model.assert_not_called()



@pytest.mark.parametrize("extra", [[], ["--preview"], ["--model", "test.onnx"]])
def test_contours_require_preview_and_model_before_capture(monkeypatch, extra):
    monkeypatch.setattr(sys, "argv", ["sanvic", "--preview-contours", *extra])
    with patch("sanvic.cli.open_source") as source, patch("sanvic.cli.YoloXDetector") as model:
        with pytest.raises(SystemExit) as failure:
            main()
    assert failure.value.code == 1
    source.assert_not_called()
    model.assert_not_called()
