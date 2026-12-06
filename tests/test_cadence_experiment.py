from io import BytesIO
import json
from pathlib import Path
import subprocess

import numpy as np
import pytest

from sanvic.cadence_experiment import (
    combine_predictions,
    run_experiment,
    write_reference,
    _run_scene,
)
from sanvic.object_dataset import FrameReader, PredictionWriter
from sanvic.object_evaluation import ObjectPrediction
from sanvic.sources import open_source
from sanvic.synthetic import (
    OBJECT_SCENES,
    OBJECT_FRAMES,
    object_scene_frames,
    object_scene_reference,
)


@pytest.mark.parametrize("scene", OBJECT_SCENES)
@pytest.mark.parametrize("index", [0, 18, 20, 22, 23, 37])
def test_reference_matches_independently_measured_face_pixels(scene, index):
    frame = next(
        image for i, (_, image) in enumerate(object_scene_frames(scene)) if i == index
    )
    red = (frame[:, :, 2] > 150) & (frame[:, :, 1] < 80) & (frame[:, :, 0] < 80)
    white = np.all(frame >= 250, axis=2)
    y, x = np.where(red | white)
    reference = object_scene_reference(scene, index)
    if not len(x):
        assert reference == ()
    else:
        assert len(reference) == 1 and reference[0].class_id == 11
        box = reference[0].box
        assert [round(v * 640) for v in (box.x1, box.y1, box.x2, box.y2)] == [
            x.min(),
            y.min(),
            x.max() + 1,
            y.max() + 1,
        ]


def test_brief_reference_has_exactly_five_positive_frames_and_never_uses_detector():
    present = [i for i in range(OBJECT_FRAMES) if object_scene_reference("brief", i)]
    assert present == [18, 19, 20, 21, 22]
    assert object_scene_reference("brief", 68) == object_scene_reference("brief", 18)


@pytest.mark.parametrize("scene", OBJECT_SCENES)
def test_sources_are_local_bounded_and_do_not_reuse_writable_frame_arrays(scene):
    with open_source(f"synthetic_object_{scene}", 0.1) as source:
        images = list(source.frames)
    assert [t for t, _ in images] == [0, 0.04, 0.08]
    untouched = images[1][1].copy()
    images[0][1][:] = 0
    assert np.array_equal(images[1][1], untouched)


@pytest.mark.parametrize(
    "scene,index", [("unknown", 0), ("static", -1), ("static", True)]
)
def test_invalid_reference_configuration(scene, index):
    with pytest.raises(ValueError):
        object_scene_reference(scene, index)


@pytest.mark.parametrize("seconds", [0, -1, float("nan"), float("inf"), 121])
def test_scene_duration_bounds(seconds):
    with pytest.raises(ValueError):
        list(object_scene_frames("static", seconds))


def test_reference_is_complete_ordered_and_reproducible(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    write_reference(first)
    write_reference(second)
    assert first.read_bytes() == second.read_bytes()
    reader = FrameReader(BytesIO(first.read_bytes()), "reference")
    rows = list(reader)
    assert len(rows) == 200
    assert [r.key for r in rows] == sorted(r.key for r in rows)
    assert sum(len(row.reference) for row in rows) == 105
    with pytest.raises(FileExistsError):
        write_reference(first)


def fake_scene(scene, mode, model, folder):
    count = 0
    with (folder / f"{scene}.jsonl").open("w") as handle:
        writer = PredictionWriter(handle, scene, {}, score_floor=0.4)
        indices = (
            (0, 18, 25) if mode == "burst" else range(0, OBJECT_FRAMES, 25 // mode)
        )
        for index in indices:
            writer.write(
                index,
                tuple(
                    ObjectPrediction(obj, 0.9)
                    for obj in object_scene_reference(scene, index)
                ),
            )
            count += 1
        writer.finish()
    return {
        "input_frames": 50,
        "sampled_frames": 50,
        "environment": {"test_double": True},
        "engine_settings": {"test_double": True},
        "object_export": {"enabled": True, "records": count},
        "cpu_seconds": 1,
        "wall_seconds": 2,
        "process_wall_seconds": 3,
        "object_detection": {
            "enabled": True,
            "frames_inferred": count,
            "model_id": "test_double",
            "model_sha256": "0" * 64,
            "model_size_bytes": 1,
            "backend": "test_double",
            "settings": {"test_double": True},
            "load_wall_seconds": 0.1,
        },
    }


def test_orchestration_alternates_and_evaluates_full_corpus_with_test_doubles(
    monkeypatch, tmp_path
):
    calls = []

    def worker(scene, mode, model, folder):
        calls.append((scene, mode))
        return fake_scene(scene, mode, model, folder)

    monkeypatch.setattr("sanvic.cadence_experiment._run_scene", worker)
    model = tmp_path / "model"
    model.write_bytes(b"not a real model; worker replaced")
    folder = tmp_path / "experiment"
    result = run_experiment(model, folder, repeats=2)
    assert [mode for _, mode in calls] == [1] * 4 + [5] * 8 + [1] * 4
    assert len(result["trials"]) == 4
    assert result["input"]["independent_scenes"] is False
    for trial in result["trials"]:
        assert trial["quality"]["frames_evaluated"] == 200
        assert trial["quality"]["aligned_prediction_frames"] == trial["frames_inferred"]
        assert (
            trial["quality"]["micro"]["true_positives"]
            + trial["quality"]["micro"]["false_negatives"]
            == 105
        )
    assert result["comparisons"][0]["delta"]["micro"]["recall"] > 0
    assert result == json.loads((folder / "experiment.json").read_text())
    assert result["summary"]["1"]["cpu_seconds"] == {
        "median": 4,
        "min": 4,
        "max": 4,
        "n": 2,
    }
    with pytest.raises(FileExistsError):
        run_experiment(model, folder)


@pytest.mark.parametrize("failure", ["worker", "environment", "code", "coverage"])
def test_failed_experiment_never_publishes_final_summary(
    monkeypatch, tmp_path, failure
):
    def worker(scene, mode, model, folder):
        if failure == "worker":
            raise RuntimeError("simulated worker failure")
        result = fake_scene(scene, mode, model, folder)
        if failure == "environment" and scene == "moving":
            result["environment"]["changed"] = True
        if failure == "coverage":
            result["object_export"]["records"] = 0
        return result

    monkeypatch.setattr("sanvic.cadence_experiment._run_scene", worker)
    if failure == "code":
        fingerprints = iter(["before", "after"])
        monkeypatch.setattr(
            "sanvic.cadence_experiment._code_sha256", lambda: next(fingerprints)
        )
    model = tmp_path / "model"
    model.touch()
    folder = tmp_path / "experiment"
    with pytest.raises((ValueError, RuntimeError)):
        run_experiment(model, folder, repeats=1)
    assert not (folder / "experiment.json").exists()


@pytest.mark.parametrize("repeats", [True, 0, -1, 6, 1.5])
def test_invalid_repeats_do_not_create_output_directory(tmp_path, repeats):
    folder = tmp_path / "experiment"
    with pytest.raises(ValueError):
        run_experiment(tmp_path / "missing", folder, repeats)
    assert not folder.exists()


def test_missing_model_never_triggers_download_or_creates_output(tmp_path):
    with pytest.raises(ValueError):
        run_experiment(tmp_path / "missing", tmp_path / "output")
    assert not list(tmp_path.iterdir())


def test_burst_comparison_rotates_order_and_does_not_group_by_peak_fps(
    monkeypatch, tmp_path
):
    calls = []

    def worker(scene, mode, model, folder):
        calls.append(mode)
        return fake_scene(scene, mode, model, folder)

    monkeypatch.setattr("sanvic.cadence_experiment._run_scene", worker)
    model = tmp_path / "model"
    model.touch()
    result = run_experiment(model, tmp_path / "results", repeats=3, include_burst=True)
    assert calls == [
        m
        for order in ((1, 5, "burst"), (5, "burst", 1), ("burst", 1, 5))
        for m in order
        for _ in range(4)
    ]
    assert len(result["trials"]) == 9
    assert len(result["comparisons"]) == 6
    assert set(result["summary"]) == {"1", "5", "burst"}
    assert result["summary"]["5"]["frames_inferred"]["median"] == 40
    assert result["summary"]["burst"]["frames_inferred"]["median"] == 12
    assert all(
        t["max_inference_fps"] == 5
        for t in result["trials"]
        if t["configuration"] == "burst"
    )


@pytest.mark.parametrize("failure", [None, "footer", "session", "index", "floor"])
def test_concatenation_validates_every_export_before_publication(tmp_path, failure):
    paths = {}
    for scene in OBJECT_SCENES:
        fake_scene(scene, 1, None, tmp_path)
        paths[scene] = tmp_path / f"{scene}.jsonl"
    if failure:
        rows = [json.loads(line) for line in paths["moving"].read_text().splitlines()]
        if failure == "footer":
            rows[-1]["records"] += 1
        elif failure == "session":
            for row in rows[1:-1]:
                row["session_id"] = "wrong"
        elif failure == "index":
            rows[-2]["frame_index"] = 50
        else:
            rows[0]["score_floor"] = 0.5
        paths["moving"].write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    destination = tmp_path / "combined"
    if failure:
        with pytest.raises(ValueError):
            combine_predictions(paths, destination)
        assert not destination.exists()
        assert not list(tmp_path.glob(".sanvic-*"))
    else:
        hashes = combine_predictions(dict(reversed(list(paths.items()))), destination)
        reader = FrameReader(BytesIO(destination.read_bytes()), "predictions")
        rows = list(reader)
        assert len(rows) == 8
        assert list(hashes) == list(OBJECT_SCENES)


@pytest.mark.parametrize("mismatch", [None, "source", "mode"])
def test_worker_uses_new_local_process_and_validates_source_and_budget(
    monkeypatch, tmp_path, mismatch
):
    def child(command, **kwargs):
        assert command[1:3] == ["-m", "sanvic.cli"]
        assert "shell" not in kwargs
        assert command[command.index("--detection-fps") + 1] == "5"
        assert command[command.index("--max-object-frames") + 1] == "1"
        assert kwargs["timeout"] == 120 and kwargs["check"] is True
        json.dump(
            {
                "input_frames": 50,
                "source_kind": "wrong"
                if mismatch == "source"
                else "synthetic_object_static",
                "object_detection": {
                    "enabled": True,
                    "frames_inferred": 2,
                    "max_inference_fps": 1 if mismatch == "mode" else 5,
                },
                "object_export": {"records": 2},
            },
            kwargs["stdout"],
        )

    monkeypatch.setattr(subprocess, "run", child)
    if mismatch:
        with pytest.raises(ValueError, match="incomplete or inconsistent"):
            _run_scene("static", 5, Path("explicit-local-model"), tmp_path)
    else:
        assert (
            _run_scene("static", 5, Path("explicit-local-model"), tmp_path)[
                "process_wall_seconds"
            ]
            >= 0
        )
