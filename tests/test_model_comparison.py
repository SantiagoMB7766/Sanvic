import json
from pathlib import Path
import subprocess
from unittest.mock import Mock

import numpy as np
import pytest

import sanvic.model_comparison as study
from sanvic.validation_scenarios import ValidationCase, validate_partition_manifest


class EmptyDetector:
    def __init__(self, *args):
        pass

    def detect(self, frame):
        return ()

    def metadata(self):
        return {"kind": "test_stub_no_neural_forward"}


@pytest.fixture
def fake_models(monkeypatch, tmp_path):
    monkeypatch.setattr(study, "YoloXDetector", EmptyDetector)
    monkeypatch.setattr(study, "NanoDetDetector", EmptyDetector)
    monkeypatch.setattr(
        study,
        "comparison_cases",
        lambda: (ValidationCase(0, "single"), ValidationCase(3, "single")),
    )
    weights = tmp_path / "stub-model"
    weights.write_bytes(b"not a neural model")
    return weights


def test_registered_corpus_is_fixed_sorted_and_group_disjoint():
    cases = study.comparison_cases()
    assert len(cases) == 9
    assert {c.group for c in cases} == {0, 3, 5}
    assert {c.pattern for c in cases} == {"negative", "single", "repeat"}
    assert [c.session_id for c in cases] == sorted(c.session_id for c in cases)


def test_forward_budget_counts_failed_attempt_before_detector_and_keeps_warmup():
    detector = Mock()
    detector.detect.side_effect = ValueError("native failure")
    measured = study._MeasuredDetector(detector, 1)
    with pytest.raises(ValueError):
        measured.detect(np.zeros((1, 1, 3), dtype=np.uint8))
    assert measured.attempts == 1
    with pytest.raises(RuntimeError, match="budget"):
        measured.detect(None)
    assert measured.attempts == 1 and detector.detect.call_count == 1


def test_worker_exports_validate_and_keep_every_omission(fake_models, tmp_path):
    target = tmp_path / "worker"
    result = study.run_worker("nanodet", fake_models, target)
    study._write_references(tmp_path)
    for scope in study.SCOPES:
        with (
            (tmp_path / f"reference-{scope}.jsonl").open("rb") as refs,
            (target / f"predictions-{scope}.jsonl").open("rb") as preds,
        ):
            evaluation = study.evaluate_streams(refs, preds)
        assert all(evaluation[k] == v for k, v in result["quality"][scope].items())
        assert evaluation["micro"]["true_positives"] == 0
        assert evaluation["micro"]["false_negatives"] > 0
        assert evaluation["micro"]["precision"] is None
        assert evaluation["missing_prediction_frames"] > 0
    assert result["quality"]["all"]["frames_evaluated"] == 200
    assert result["resources"]["forward_attempts_including_warmup"] == 1 + sum(
        len(c["admitted_indices"]) for c in result["cases"]
    )
    assert result["matched_presence"]["all"]["observed_presence_runs"] == 0
    assert validate_partition_manifest(
        [
            {
                k: row[k]
                for k in ("session_id", "group_id", "partition", "stream_sha256")
            }
            for row in result["cases"]
        ]
    )


def test_budget_failure_publishes_no_completed_worker(fake_models, tmp_path):
    target = tmp_path / "failed"
    with pytest.raises(RuntimeError, match="budget"):
        study.run_worker("nanodet", fake_models, target, 1)
    assert not list(target.iterdir())


def test_existing_worker_directory_fails_before_load(
    fake_models, tmp_path, monkeypatch
):
    detector = Mock()
    monkeypatch.setattr(study, "NanoDetDetector", detector)
    with pytest.raises(FileExistsError):
        study.run_worker("nanodet", fake_models, tmp_path)
    detector.assert_not_called()


def fake_runner(monkeypatch, *, corrupt=None):
    calls = []

    def run(command, *, check, timeout, env):
        args = {command[i]: command[i + 1] for i in range(3, len(command), 2)}
        assert check is True and timeout == 300
        assert all(
            env[k] == "1"
            for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
        )
        model, target = args["--worker"], Path(args["--output-dir"])
        calls.append(model)
        study.run_worker(
            model, Path(args["--weights"]), target, int(args["--max-forwards"])
        )
        if corrupt:
            corrupt(target, len(calls))

    monkeypatch.setattr(study.subprocess, "run", run)
    return calls


def test_parent_alternates_and_rechecks_complete_exports(
    fake_models, tmp_path, monkeypatch
):
    calls = fake_runner(monkeypatch)
    result = study.run_comparison(tmp_path / "comparison", fake_models, fake_models)
    assert calls == ["yolox-s", "nanodet", "nanodet", "yolox-s", "yolox-s", "nanodet"]
    assert result["completed"] and len(result["runs"]) == 6
    comparison = result["runs"][0]["paired_comparison"]["test"]
    assert comparison["delta"]["micro"]["precision"] is None
    assert comparison["delta"]["missing_prediction_frames"] == 0
    assert json.loads((tmp_path / "comparison/experiment.json").read_text())[
        "completed"
    ]


@pytest.mark.parametrize(
    "corruption", ["footer", "source", "admissions", "quality", "drift"]
)
def test_parent_refuses_corrupt_exports_or_nonidentical_replays(
    fake_models, tmp_path, monkeypatch, corruption
):
    def corrupt(target, call):
        if corruption == "footer":
            path = target / "predictions-all.jsonl"
            lines = path.read_text().splitlines(True)
            path.write_text("".join(lines[:-1]))
            return
        path = target / "metrics.json"
        data = json.loads(path.read_text())
        if corruption == "source":
            data["code_sha256"] = "0" * 64
        elif corruption == "admissions" and call == 2:
            data["cases"][0]["admitted_indices"].append(99)
        elif corruption == "quality":
            data["quality"]["all"]["micro"]["true_positives"] += 1
        elif corruption == "drift" and call == 3:
            data["prediction_content_sha256"] = "0" * 64
        path.write_text(json.dumps(data))

    fake_runner(monkeypatch, corrupt=corrupt)
    target = tmp_path / "failed-comparison"
    with pytest.raises(ValueError):
        study.run_comparison(target, fake_models, fake_models)
    assert not (target / "experiment.json").exists()


def test_timeout_never_announces_completed_comparison(
    fake_models, tmp_path, monkeypatch
):
    run = Mock(side_effect=subprocess.TimeoutExpired("worker", 300))
    monkeypatch.setattr(study.subprocess, "run", run)
    target = tmp_path / "timeout"
    with pytest.raises(subprocess.TimeoutExpired):
        study.run_comparison(target, fake_models, fake_models)
    assert not (target / "experiment.json").exists()


@pytest.mark.parametrize(
    "repetitions,budget",
    [(True, 200), (0, 200), (6, 200), (3, True), (3, 0), (3, 1001)],
)
def test_invalid_bounds_fail_without_work(
    fake_models, tmp_path, monkeypatch, repetitions, budget
):
    run = Mock()
    monkeypatch.setattr(study.subprocess, "run", run)
    target = tmp_path / "invalid"
    with pytest.raises(ValueError):
        study.run_comparison(target, fake_models, fake_models, repetitions, budget)
    assert not target.exists()
    run.assert_not_called()
