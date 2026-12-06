"""Bounded reproducible cadence experiment on four correlated drawn fixtures."""

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

from .compare_objects import compare_reports
from .evaluate_objects import evaluate_streams
from .object_dataset import FrameReader, _write_json, new_output
from .synthetic import (
    OBJECT_SCENES,
    OBJECT_SECONDS,
    OBJECT_FPS,
    OBJECT_FRAMES,
    object_scene_reference,
)


MODES = (1, 5)
_COST = ("cpu_seconds", "wall_seconds", "process_wall_seconds", "frames_inferred")


def write_reference(path: Path) -> None:
    with new_output(path) as output:
        _write_json(
            output,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "reference",
                "metadata": {
                    "fixture": "drawn_stop_v1",
                    "reference": "renderer_geometry",
                },
            },
        )
        for scene in OBJECT_SCENES:
            for index in range(OBJECT_FRAMES):
                objects = []
                for item in object_scene_reference(scene, index):
                    b = item.box
                    objects.append(
                        {"class_id": item.class_id, "box": [b.x1, b.y1, b.x2, b.y2]}
                    )
                _write_json(
                    output,
                    {
                        "kind": "frame",
                        "session_id": scene,
                        "frame_index": index,
                        "objects": objects,
                    },
                )
        _write_json(
            output, {"kind": "end", "records": len(OBJECT_SCENES) * OBJECT_FRAMES}
        )


def combine_predictions(paths: dict[str, Path], destination: Path) -> dict[str, str]:
    """Validate complete scene exports and concatenate in corpus order, not file order."""
    if set(paths) != set(OBJECT_SCENES):
        raise ValueError("Expected exactly the configured scene exports")
    records, hashes = 0, {}
    with new_output(destination) as output:
        _write_json(
            output,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "predictions",
                "score_floor": 0.4,
                "metadata": {"fixture": "drawn_stop_v1"},
            },
        )
        for scene in OBJECT_SCENES:
            with paths[scene].open("rb") as handle:
                reader = FrameReader(handle, "predictions")
                if reader.score_floor != 0.4:
                    raise ValueError("Experiment exports require score floor 0.4")
                for frame in reader:
                    if frame.session_id != scene or frame.frame_index >= OBJECT_FRAMES:
                        raise ValueError(
                            "Prediction is outside the configured scene scope"
                        )
                    objects = []
                    for prediction in frame.predicted:
                        b = prediction.object.box
                        objects.append(
                            {
                                "class_id": prediction.object.class_id,
                                "box": [b.x1, b.y1, b.x2, b.y2],
                                "score": prediction.score,
                            }
                        )
                    _write_json(
                        output,
                        {
                            "kind": "frame",
                            "session_id": scene,
                            "frame_index": frame.frame_index,
                            "objects": objects,
                        },
                    )
                    records += 1
                hashes[scene] = reader.sha256
        _write_json(output, {"kind": "end", "records": records})
    return hashes


def _code_sha256() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(f"sanvic/{path.name}".encode() + b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _run_scene(scene: str, mode: int | str, model: Path, folder: Path) -> dict:
    if mode not in (*MODES, "burst"):
        raise ValueError("Unknown experiment configuration")
    peak_fps = 5 if mode == "burst" else mode
    command = [
        sys.executable,
        "-m",
        "sanvic.cli",
        "--source",
        f"synthetic_object_{scene}",
        "--seconds",
        str(OBJECT_SECONDS),
        "--model",
        str(model),
        "--detection-fps",
        "1" if mode == "burst" else str(mode),
        "--opencv-threads",
        "1",
        "--max-object-frames",
        "1",
        "--objects-jsonl",
        str(folder / f"{scene}.jsonl"),
        "--session-id",
        scene,
    ]
    if mode == "burst":
        command.append("--detection-burst")
    start = time.perf_counter()
    with (folder / f"{scene}.metrics.json").open("x", encoding="utf-8") as output:
        subprocess.run(
            command,
            check=True,
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
        )
    elapsed = time.perf_counter() - start
    result = json.loads((folder / f"{scene}.metrics.json").read_text(encoding="utf-8"))
    if (
        result["input_frames"] != OBJECT_FRAMES
        or result["source_kind"] != f"synthetic_object_{scene}"
        or not result["object_detection"]["enabled"]
        or result["object_detection"]["max_inference_fps"] != peak_fps
        or (
            mode == "burst"
            and (
                result.get("inference_policy", {}).get("kind") != "motion_burst"
                or result["inference_policy"].get("settings", {}).get("baseline_fps")
                != 1
            )
        )
        or result["object_export"]["records"]
        != result["object_detection"]["frames_inferred"]
    ):
        raise ValueError("Scene worker returned incomplete or inconsistent metrics")
    result["process_wall_seconds"] = elapsed
    return result


def run_experiment(
    model: Path, output_dir: Path, repeats: int = 3, *, include_burst: bool = False
) -> dict:
    """A new directory per run. Incomplete runs never publish experiment.json.

    Raw scene exports/metrics remain as diagnostics after failure. Three repeats
    are descriptive timing repeats, not independent samples of detector quality.
    """
    if type(repeats) is not int or not 1 <= repeats <= 5:
        raise ValueError("Repetitions must be an integer in [1,5]")
    if type(include_burst) is not bool:
        raise ValueError("include_burst must be a boolean")
    if not model.is_file():
        raise ValueError("Provide the existing approved local ONNX model explicitly")
    fingerprint = _code_sha256()
    output_dir.mkdir()
    reference = output_dir / "reference.jsonl"
    write_reference(reference)
    trials, comparisons = [], []
    modes = (*MODES, "burst") if include_burst else MODES
    policies = {}
    environment = settings = detector_settings = model_metadata = None
    for repetition in range(1, repeats + 1):
        if include_burst:
            offset = (repetition - 1) % len(modes)
            order = modes[offset:] + modes[:offset]
        else:
            order = MODES if repetition % 2 else tuple(reversed(MODES))
        session_paths = {}
        for mode in order:
            folder = output_dir / f"r{repetition}-fps{mode}"
            folder.mkdir()
            scenes = {
                scene: _run_scene(scene, mode, model, folder) for scene in OBJECT_SCENES
            }
            for scene in scenes.values():
                declared = scene.get("inference_policy", {})
                policy = {k: declared[k] for k in ("kind", "settings") if k in declared}
                if policy != policies.setdefault(str(mode), policy):
                    raise ValueError("Inference policy changed during the experiment")
                signature = {
                    k: scene["object_detection"][k]
                    for k in ("model_id", "model_sha256", "model_size_bytes", "backend")
                }
                if environment is None:
                    environment, settings = (
                        scene["environment"],
                        scene["engine_settings"],
                    )
                    detector_settings, model_metadata = (
                        scene["object_detection"]["settings"],
                        signature,
                    )
                if (
                    scene["environment"] != environment
                    or scene["engine_settings"] != settings
                    or scene["object_detection"]["settings"] != detector_settings
                    or signature != model_metadata
                ):
                    raise ValueError(
                        "Experiment environment or detector configuration changed"
                    )
            predictions = folder / "predictions.jsonl"
            hashes = combine_predictions(
                {s: folder / f"{s}.jsonl" for s in OBJECT_SCENES}, predictions
            )
            sessions = folder / "sessions.jsonl"
            with (
                reference.open("rb") as refs,
                predictions.open("rb") as preds,
                new_output(sessions) as sink,
            ):
                quality = evaluate_streams(
                    refs, preds, session_report=sink, partition="test"
                )
            if quality["aligned_prediction_frames"] != sum(
                s["object_export"]["records"] for s in scenes.values()
            ):
                raise ValueError(
                    "Exported inference counts disagree with evaluated coverage"
                )
            session_paths[mode] = sessions
            trials.append(
                {
                    "repetition": repetition,
                    "configuration": str(mode),
                    "max_inference_fps": 5 if mode == "burst" else mode,
                    "quality": quality,
                    "source_export_sha256": hashes,
                    "cpu_seconds": sum(s["cpu_seconds"] for s in scenes.values()),
                    "wall_seconds": sum(s["wall_seconds"] for s in scenes.values()),
                    "process_wall_seconds": sum(
                        s["process_wall_seconds"] for s in scenes.values()
                    ),
                    "model_load_wall_seconds": sum(
                        s["object_detection"]["load_wall_seconds"]
                        for s in scenes.values()
                    ),
                    "frames_inferred": sum(
                        s["object_detection"]["frames_inferred"]
                        for s in scenes.values()
                    ),
                    "scene_metrics": {
                        name: {
                            "cpu_seconds": s["cpu_seconds"],
                            "wall_seconds": s["wall_seconds"],
                            "input_frames": s["input_frames"],
                            "sampled_frames": s["sampled_frames"],
                            "frames_inferred": s["object_detection"]["frames_inferred"],
                            "policy_counters": s.get("inference_policy", {}).get(
                                "counters"
                            ),
                        }
                        for name, s in scenes.items()
                    },
                }
            )
        for candidate_mode in modes[1:]:
            suffix = "-burst-deltas" if candidate_mode == "burst" else "-deltas"
            with (
                session_paths[1].open("rb") as baseline,
                session_paths[candidate_mode].open("rb") as candidate,
                new_output(output_dir / f"r{repetition}{suffix}.jsonl") as sink,
            ):
                comparisons.append(
                    {
                        **compare_reports(baseline, candidate, session_report=sink),
                        "candidate_configuration": str(candidate_mode),
                    }
                )
    if _code_sha256() != fingerprint:
        raise ValueError("Source code changed during the experiment")
    summary = {}
    for mode in modes:
        group = [t for t in trials if t["configuration"] == str(mode)]
        summary[str(mode)] = {}
        for key in _COST:
            values = [t[key] for t in group]
            summary[str(mode)][key] = {
                "median": statistics.median(values),
                "min": min(values),
                "max": max(values),
                "n": len(values),
            }
    result = {
        "schema_version": 1,
        "code_sha256": fingerprint,
        "environment": environment,
        "engine_settings": settings,
        "detector_settings": detector_settings,
        "model": model_metadata,
        "repeats_per_mode": repeats,
        "configurations": policies,
        "include_burst": include_burst,
        "input": {
            "fixture": "drawn_stop_v1",
            "scenes": list(OBJECT_SCENES),
            "seconds_per_scene": OBJECT_SECONDS,
            "fps": OBJECT_FPS,
            "frames_per_scene": OBJECT_FRAMES,
            "independent_scenes": False,
        },
        "timing_scope": "four_fresh_processes_per_trial; engine_times_exclude_model_load; process_wall_includes_startup",
        "trials": trials,
        "comparisons": comparisons,
        "summary": summary,
    }
    with new_output(output_dir / "experiment.json") as output:
        output.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument(
        "--include-burst",
        action="store_true",
        help="Compare 1/5 FPS and bounded motion-onset bursts, rotating configuration order",
    )
    args = parser.parse_args()
    try:
        result = run_experiment(
            args.model, args.output_dir, args.repeats, include_burst=args.include_burst
        )
        print(
            json.dumps(
                {
                    "completed": True,
                    "repeats_per_mode": args.repeats,
                    "summary": result["summary"],
                },
                indent=2,
            )
        )
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(
            1,
            f"Cadence experiment: {type(exc).__name__}; no completed experiment published\n",
        )


if __name__ == "__main__":
    main()
