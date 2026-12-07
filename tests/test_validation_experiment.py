from io import BytesIO, StringIO
import json
import sys
from unittest.mock import patch

import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.evaluate_objects import evaluate_streams
from sanvic.object_dataset import FrameReader
from sanvic.validation_experiment import main, run_validation
from sanvic.validation_scenarios import ValidationCase


class Model:
    def __init__(self):
        self.calls = 0

    def metadata(self):
        return {"kind": "explicit_test_double"}

    def detect(self, frame):
        self.calls += 1
        box = ValidationCase(3, "single").reference(21)[0].box
        return (
            Detection(
                11,
                "stop sign",
                0.9,
                tuple(v * 640 for v in (box.x1, box.y1, box.x2, box.y2)),
            ),
        )


def test_grouped_study_streams_all_reference_and_suppresses_global_negative_motion():
    cases, reference = StringIO(), StringIO()
    with patch("sanvic.validation_experiment.YoloXDetector") as model:
        result = run_validation(
            [ValidationCase(0, "negative"), ValidationCase(3, "single")],
            case_report=cases,
            reference_report=reference,
        )
    model.assert_not_called()
    assert result["partition_checks"]["cases"] == {"validation": 1, "test": 1}
    raw = result["partitions"]["validation"]["raw"]
    candidate = result["partitions"]["validation"]["compensated"]
    assert (
        raw["engine"]["active_frames"] > 0 and candidate["engine"]["active_frames"] == 0
    )
    assert raw["engine"]["sampled_frames"] > candidate["engine"]["sampled_frames"]
    assert candidate["policies"]["burst"]["admission"]["positive_frames"] == 0
    reader = FrameReader(BytesIO(reference.getvalue().encode()), "reference")
    assert len(list(reader)) == 200 and reader.sha256 == result["reference_sha256"]
    records = [json.loads(line) for line in cases.getvalue().splitlines()]
    assert records[0]["kind"] == "manifest" and records[-1]["cases"] == 2


def test_neural_union_reconstructed_per_profile_and_mode_matches_independent_evaluator(
    tmp_path,
):
    model_path = tmp_path / "model.onnx"
    model_path.touch()
    cases, reference, predictions = StringIO(), StringIO(), StringIO()
    model = Model()
    with patch(
        "sanvic.validation_experiment.YoloXDetector", return_value=model
    ) as loader:
        result = run_validation(
            [ValidationCase(3, "negative"), ValidationCase(3, "single")],
            model=model_path,
            case_report=cases,
            neural_reference_report=reference,
            prediction_report=predictions,
        )
    loader.assert_called_once()
    case_rows = [json.loads(line) for line in cases.getvalue().splitlines()]
    case_map = {r["session_id"]: r for r in case_rows if r["kind"] == "case"}
    pred_rows = [json.loads(line) for line in predictions.getvalue().splitlines()]
    reader = FrameReader(BytesIO(predictions.getvalue().encode()), "predictions")
    union = list(reader)
    assert len(union) == model.calls == result["neural"]["unique_forward_attempts"]
    for profile in ("raw", "compensated"):
        for mode in ("1", "5", "burst"):
            selected = [
                r
                for r in pred_rows[1:-1]
                if r["frame_index"]
                in case_map[r["session_id"]]["profiles"][profile][mode][
                    "admitted_indices"
                ]
            ]
            encoded = "".join(
                json.dumps(r) + "\n"
                for r in [
                    pred_rows[0],
                    *selected,
                    {"kind": "end", "records": len(selected)},
                ]
            ).encode()
            actual = evaluate_streams(
                BytesIO(reference.getvalue().encode()), BytesIO(encoded)
            )
            expected = result["partitions"]["test"][profile]["policies"][mode][
                "neural"
            ]["objects"]
            assert all(actual[k] == v for k, v in expected.items())
            assert (
                actual["micro"]["false_positives"] > 0
            )  # fake detections on negatives remain FPs


@pytest.mark.parametrize("failure", ["budget", "model", "fingerprint", "serialization"])
def test_failure_never_publishes_partial_grouped_outputs(
    monkeypatch, tmp_path, capsys, failure
):
    folder = tmp_path / "run"
    model_path = tmp_path / "model.onnx"
    model_path.touch()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "validation",
            "--output-dir",
            str(folder),
            "--model",
            str(model_path),
            "--max-neural-forwards",
            "1" if failure == "budget" else "240",
        ],
    )
    model = Model()
    if failure == "model":
        model.detect = lambda frame: (_ for _ in ()).throw(
            RuntimeError("model failure")
        )
    actual_run = run_validation

    def short_run(**kwargs):
        result = actual_run([ValidationCase(3, "single")], **kwargs)
        if failure == "serialization":
            result["invalid"] = float("nan")
        return result

    with (
        patch("sanvic.validation_experiment.YoloXDetector", return_value=model),
        patch("sanvic.validation_experiment.run_validation", side_effect=short_run),
        patch(
            "sanvic.validation_experiment._code_sha256",
            side_effect=["a", "b"] if failure == "fingerprint" else ["a", "a"],
        ),
    ):
        with pytest.raises(SystemExit):
            main()
    assert not list(folder.iterdir())
    assert capsys.readouterr().out == ""
    if failure == "budget":
        assert model.calls == 1


def test_renamed_identical_render_stream_rejected_even_with_disjoint_group_labels():
    frame = np.zeros((640, 640, 3), dtype=np.uint8)

    def cloned(case):
        for i in range(100):
            yield i / 25, frame

    with patch("sanvic.validation_experiment.validation_frames", cloned):
        with pytest.raises(ValueError, match="renamed identical"):
            run_validation(
                [ValidationCase(0, "negative"), ValidationCase(3, "negative")]
            )


@pytest.mark.parametrize("budget", [0, -1, True, 1.5, 1001])
def test_invalid_budget_rejected_without_model(budget):
    with patch("sanvic.validation_experiment.YoloXDetector") as model:
        with pytest.raises(ValueError):
            run_validation([ValidationCase(3, "single")], max_neural_forwards=budget)
    model.assert_not_called()


def test_existing_directory_rejected_before_study(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["validation", "--output-dir", str(tmp_path)])
    with patch("sanvic.validation_experiment.run_validation") as run:
        with pytest.raises(SystemExit):
            main()
    run.assert_not_called()
