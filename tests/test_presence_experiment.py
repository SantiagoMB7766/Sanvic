from io import BytesIO, StringIO
import json
import sys
from unittest.mock import patch

import pytest

from sanvic.detection import Detection
from sanvic.evaluate_objects import evaluate_streams
from sanvic.object_dataset import FrameReader
from sanvic.presence_experiment import main, run_sweep
from sanvic.scenarios import Scenario
from sanvic.synthetic import object_scene_reference


def rows(output):
    return [json.loads(line) for line in output.getvalue().splitlines()]


class Model:
    def __init__(self):
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        box = object_scene_reference("static", 0)[0].box
        return (
            Detection(
                11,
                "stop sign",
                0.9,
                tuple(v * 640 for v in (box.x1, box.y1, box.x2, box.y2)),
            ),
        )

    def metadata(self):
        return {"kind": "explicit_test_double"}


def test_admission_sweep_never_loads_model_and_streams_complete_coverage():
    case_output, reference = StringIO(), StringIO()
    with patch("sanvic.presence_experiment.YoloXDetector") as loader:
        result = run_sweep(
            [Scenario(0, 5, "static")],
            case_report=case_output,
            reference_report=reference,
        )
    loader.assert_not_called()
    assert result["neural"]["shared_unique_forward_attempts"] == 0
    assert result["admission_observation"]["1"]["observed_presence_runs"] == 0
    assert result["admission_observation"]["5"]["observed_presence_runs"] == 1
    assert result["admission_observation"]["burst"]["observed_presence_runs"] == 1
    reader = FrameReader(BytesIO(reference.getvalue().encode()), "reference")
    assert len(list(reader)) == 100
    assert reader.sha256 == result["reference_sha256"]
    header, case, end = rows(case_output)
    assert (
        header["kind"] == "manifest" and case["kind"] == "case" and end["kind"] == "end"
    )
    assert case["neural"] is None
    assert (
        case["admission_observation"]["burst"]["run"]["first_observation_frame"] == 10
    )
    for mode in ("1", "5", "burst"):
        assert result["admission_observation"][mode]["positive_frames"] == 5
        assert result["admission_observation"][mode]["frames_evaluated"] == 100


def test_union_forward_is_reused_and_per_mode_results_match_independent_jsonl_evaluator(
    tmp_path,
):
    model_path = tmp_path / "model.onnx"
    model_path.touch()
    case_output, reference, predictions = StringIO(), StringIO(), StringIO()
    model = Model()
    with patch(
        "sanvic.presence_experiment.YoloXDetector", return_value=model
    ) as loader:
        result = run_sweep(
            [Scenario(0, 5, "static")],
            model=model_path,
            case_report=case_output,
            neural_reference_report=reference,
            prediction_report=predictions,
        )
    loader.assert_called_once()
    case = rows(case_output)[1]
    policies = case["admission_observation"]
    union = set().union(*(set(policies[m]["admitted_indices"]) for m in policies))
    assert (
        model.calls == len(union) == result["neural"]["shared_unique_forward_attempts"]
    )
    assert model.calls < sum(len(policies[m]["admitted_indices"]) for m in policies)
    parsed = FrameReader(BytesIO(predictions.getvalue().encode()), "predictions")
    assert {frame.frame_index for frame in parsed} == union
    ref_reader = FrameReader(BytesIO(reference.getvalue().encode()), "reference")
    assert len(list(ref_reader)) == 100
    assert ref_reader.sha256 == result["neural"]["reference_sha256"]
    prediction_rows = rows(predictions)
    for mode in policies:
        selected = [
            r
            for r in prediction_rows[1:-1]
            if r["frame_index"] in policies[mode]["admitted_indices"]
        ]
        data = (
            "\n".join(
                json.dumps(r)
                for r in [
                    prediction_rows[0],
                    *selected,
                    {"kind": "end", "records": len(selected)},
                ]
            )
            + "\n"
        )
        quality = evaluate_streams(
            BytesIO(reference.getvalue().encode()), BytesIO(data.encode())
        )
        expected = result["neural"]["objects"][mode]
        for key in expected:
            assert expected[key] == quality[key]
        assert case["neural"][mode]["objects"] == expected
    # This detector intentionally returns a box on absent frames: FPs are retained.
    assert result["neural"]["objects"]["5"]["micro"]["false_positives"] > 0


@pytest.mark.parametrize(
    "cases",
    [
        [],
        [None],
        [Scenario(0, 5, "static")] * 2,
        [Scenario(1, 5, "static"), Scenario(0, 5, "static")],
    ],
)
def test_invalid_case_sequence_rejected_before_model(cases):
    with patch("sanvic.presence_experiment.YoloXDetector") as model:
        with pytest.raises(ValueError):
            run_sweep(cases)
    model.assert_not_called()


@pytest.mark.parametrize("budget", [0, -1, True, 1.5, 1001])
def test_invalid_neural_budget_rejected_before_model(budget):
    with patch("sanvic.presence_experiment.YoloXDetector") as model:
        with pytest.raises(ValueError):
            run_sweep([Scenario(0, 5, "static")], max_neural_forwards=budget)
    model.assert_not_called()


@pytest.mark.parametrize("failure", ["budget", "model", "fingerprint", "serialization"])
def test_late_failure_does_not_publish_any_complete_output(
    monkeypatch, capsys, tmp_path, failure
):
    folder = tmp_path / "run"
    model_path = tmp_path / "model.onnx"
    model_path.touch()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "presence-study",
            "--output-dir",
            str(folder),
            "--model",
            str(model_path),
            "--max-neural-forwards",
            "1" if failure == "budget" else "160",
        ],
    )
    model = Model()
    if failure == "model":
        model.detect = lambda frame: (_ for _ in ()).throw(
            RuntimeError("forward failure")
        )
    from sanvic.presence_experiment import run_sweep as actual_sweep

    def short_sweep(**kwargs):
        result = actual_sweep([Scenario(0, 5, "static")], **kwargs)
        if failure == "serialization":
            result["invalid"] = float("nan")
        return result

    with (
        patch("sanvic.presence_experiment.YoloXDetector", return_value=model),
        patch("sanvic.presence_experiment.run_sweep", side_effect=short_sweep),
        patch(
            "sanvic.presence_experiment._code_sha256",
            side_effect=["a", "b"] if failure == "fingerprint" else ["a", "a"],
        ),
    ):
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 1
    assert not list(folder.iterdir())
    assert capsys.readouterr().out == ""
    if failure == "budget":
        assert model.calls == 1


def test_existing_output_directory_prevents_all_work(monkeypatch, tmp_path):
    folder = tmp_path / "run"
    folder.mkdir()
    (folder / "evidence").write_text("preserve")
    monkeypatch.setattr(sys, "argv", ["presence-study", "--output-dir", str(folder)])
    with patch("sanvic.presence_experiment.run_sweep") as run:
        with pytest.raises(SystemExit):
            main()
    run.assert_not_called()
    assert (folder / "evidence").read_text() == "preserve"


def test_neural_reference_requires_model_and_nonselected_cases_do_not_load_it(tmp_path):
    model_path = tmp_path / "model.onnx"
    model_path.touch()
    with patch("sanvic.presence_experiment.YoloXDetector") as model:
        with pytest.raises(ValueError):
            run_sweep([Scenario(1, 5, "static")], model=model_path)
        with pytest.raises(ValueError):
            run_sweep([Scenario(0, 5, "static")], neural_reference_report=StringIO())
    model.assert_not_called()


def test_sink_alias_rejected_and_mutating_original_case_list_cannot_expand_work():
    output = StringIO()
    with pytest.raises(ValueError):
        run_sweep(
            [Scenario(0, 5, "static")], case_report=output, reference_report=output
        )
    cases = [Scenario(0, 5, "static")]

    class MutatingSink(StringIO):
        def write(self, text):
            if len(cases) == 1:
                cases.append(Scenario(1, 5, "static"))
            return super().write(text)

    result = run_sweep(cases, case_report=MutatingSink())
    assert len(cases) == 2
    assert result["case_count"] == 1
