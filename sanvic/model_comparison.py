"""Fixed, bounded CPU model comparison in fresh processes; no downloads/fitting."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import time

import cv2
import numpy as np

from .benchmark import _peak_rss_bytes
from .cadence_experiment import _code_sha256
from .compare_objects import compare_reports
from .detection import DetectionSettings, YoloXDetector
from .engine import Engine, Settings
from .evaluate_objects import evaluate_streams
from .nanodet import NanoDetDetector
from .object_dataset import _write_json, new_output
from .object_evaluation import ObjectEvaluator
from .presence_experiment import _normalize, _objects
from .validation_experiment import FIXTURE, GAP, _Policy, _finished
from .validation_scenarios import (
    FRAMES,
    ValidationCase,
    validate_partition_manifest,
    validation_frames,
)


MODELS = ("yolox-s", "nanodet")
PARTITIONS = ("validation", "test")
SCOPES = ("all", *PARTITIONS)


def comparison_cases() -> tuple[ValidationCase, ...]:
    """Registered in issue #44 before neural execution; related synthetic scenes."""
    return tuple(
        sorted(
            (
                ValidationCase(g, p)
                for g in (0, 3, 5)
                for p in ("negative", "single", "repeat")
            ),
            key=lambda c: c.session_id,
        )
    )


class _MeasuredDetector:
    """Budget counts attempts, including the one warmup, before calling native code."""

    def __init__(self, detector, budget: int):
        self.detector, self.budget = detector, budget
        self.attempts = 0
        self.cpu = self.wall = 0.0

    def detect(self, frame: np.ndarray) -> tuple:
        if self.attempts >= self.budget:
            raise RuntimeError("Forward budget exhausted; no completed comparison")
        self.attempts += 1
        cpu, wall = time.process_time(), time.perf_counter()
        try:
            return self.detector.detect(frame)
        finally:
            self.cpu += time.process_time() - cpu
            self.wall += time.perf_counter() - wall


def _manifest(role: str) -> dict:
    return {
        "kind": "manifest",
        "schema_version": 1,
        "role": role,
        **({"score_floor": 0.4} if role == "predictions" else {}),
        "metadata": {"fixture": FIXTURE, "study": "fixed_model_comparison_v1"},
    }


def _write_references(directory: Path) -> None:
    with ExitStack() as stack:
        sinks = {
            s: stack.enter_context(new_output(directory / f"reference-{s}.jsonl"))
            for s in SCOPES
        }
        counts = dict.fromkeys(SCOPES, 0)
        for sink in sinks.values():
            _write_json(sink, _manifest("reference"))
        for case in comparison_cases():
            for index in range(FRAMES):
                row = {
                    "kind": "frame",
                    "session_id": case.session_id,
                    "frame_index": index,
                    "objects": _objects(case.reference(index)),
                }
                for scope in ("all", case.partition):
                    _write_json(sinks[scope], row)
                    counts[scope] += 1
        for scope, sink in sinks.items():
            _write_json(sink, {"kind": "end", "records": counts[scope]})


def run_worker(model: str, weights: Path, directory: Path, budget: int = 200) -> dict:
    """One model/load per worker; outputs publish only after complete case validation.

    Intended for a fresh process. API tests may inject a non-neural detector;
    those tests do not provide comparable process RSS or inference measurements.
    """
    if model not in MODELS or type(budget) is not int or not 1 <= budget <= 1000:
        raise ValueError("Invalid model or bounded forward budget")
    directory.mkdir()
    fingerprint = _code_sha256()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    rss_before = _peak_rss_bytes()
    cpu, wall = time.process_time(), time.perf_counter()
    detector = (YoloXDetector if model == "yolox-s" else NanoDetDetector)(
        weights, DetectionSettings()
    )
    load = {
        "cpu_seconds": time.process_time() - cpu,
        "wall_seconds": time.perf_counter() - wall,
    }
    measured = _MeasuredDetector(detector, budget)
    measured.detect(np.zeros((640, 640, 3), dtype=np.uint8))
    warm = {"cpu_seconds": measured.cpu, "wall_seconds": measured.wall}
    presence = {s: _finished() for s in SCOPES}
    objects = {s: ObjectEvaluator() for s in SCOPES}
    rows, registrations = [], []
    cpu, wall = time.process_time(), time.perf_counter()
    with ExitStack() as stack:
        metrics = stack.enter_context(new_output(directory / "metrics.json"))
        sinks = {
            s: stack.enter_context(new_output(directory / f"predictions-{s}.jsonl"))
            for s in SCOPES
        }
        counts = dict.fromkeys(SCOPES, 0)
        prediction_digest = hashlib.sha256()
        for sink in sinks.values():
            _write_json(sink, _manifest("predictions"))
        for case in comparison_cases():
            engine = Engine(Settings(max_gap_seconds=GAP))
            # Reuse the production admission/presence replay, but call the real
            # detector only after admission. The internal stub performs no forward.
            policy = _Policy("5")
            stream = hashlib.sha256()
            for index, (now, frame) in enumerate(validation_frames(case)):
                stream.update(struct.pack("!d", now))
                stream.update(memoryview(frame))
                admitted = policy.allow(frame, now, engine.process(frame, now))
                predictions = (
                    _normalize(measured.detect(frame), frame) if admitted else ()
                )
                if admitted:
                    items = [
                        {**item, "score": p.score}
                        for item, p in zip(
                            _objects(tuple(p.object for p in predictions)), predictions
                        )
                    ]
                    row = {
                        "kind": "frame",
                        "session_id": case.session_id,
                        "frame_index": index,
                        "objects": items,
                    }
                    prediction_digest.update(
                        json.dumps(row, sort_keys=True, allow_nan=False).encode()
                    )
                    for scope in ("all", case.partition):
                        _write_json(sinks[scope], row)
                        counts[scope] += 1
                policy.update(
                    index, now, case.reference(index), predictions, admitted, True
                )
            if engine.frames != FRAMES:
                raise ValueError("Incomplete corpus stream")
            registration = {
                "session_id": case.session_id,
                "group_id": case.group_id,
                "partition": case.partition,
                "stream_sha256": stream.hexdigest(),
            }
            registrations.append(registration)
            result = policy.finish(True)
            rows.append({**registration, **result})
            for scope in ("all", case.partition):
                presence[scope].merge(policy.matched)
                objects[scope].merge(policy.objects)
        checks = validate_partition_manifest(registrations)
        if measured.attempts != counts["all"] + 1 or _code_sha256() != fingerprint:
            raise ValueError("Forward counts or source fingerprint changed")
        for scope, sink in sinks.items():
            _write_json(sink, {"kind": "end", "records": counts[scope]})
        result = {
            "schema_version": 1,
            "model": model,
            "model_metadata": detector.metadata(),
            "code_sha256": fingerprint,
            "engine": asdict(Settings(max_gap_seconds=GAP)),
            "policy": {"max_fps": 5, "warmup_forwards": 1, "forward_budget": budget},
            "environment": {
                "python": platform.python_version(),
                "numpy": np.__version__,
                "opencv": cv2.__version__,
                "os": platform.system(),
                "architecture": platform.machine(),
                "opencv_threads": cv2.getNumThreads(),
                "opencl": cv2.ocl.useOpenCL(),
            },
            "partition_checks": checks,
            "cases": rows,
            "quality": {s: objects[s].summary() for s in SCOPES},
            "matched_presence": {s: presence[s].summary() for s in SCOPES},
            "prediction_content_sha256": prediction_digest.hexdigest(),
            "resources": {
                "load": load,
                "warmup": warm,
                "dataset_inference_cpu_seconds": measured.cpu - warm["cpu_seconds"],
                "dataset_inference_wall_seconds": measured.wall - warm["wall_seconds"],
                "dataset_total_cpu_seconds": time.process_time() - cpu,
                "dataset_total_wall_seconds": time.perf_counter() - wall,
                "forward_attempts_including_warmup": measured.attempts,
                "dataset_forwards": counts["all"],
                "process_peak_rss_bytes_before_load": rss_before,
                "process_peak_rss_bytes": _peak_rss_bytes(),
            },
        }
        metrics.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


def run_comparison(
    directory: Path, yolox: Path, nanodet: Path, repetitions: int = 3, budget: int = 200
) -> dict:
    if type(repetitions) is not int or not 1 <= repetitions <= 5:
        raise ValueError("Repetitions must be an integer in [1,5]")
    if type(budget) is not int or not 1 <= budget <= 1000:
        raise ValueError("Invalid bounded forward budget")
    if not yolox.is_file() or not nanodet.is_file():
        raise ValueError("Both explicit local model files are required")
    fingerprint = _code_sha256()
    directory.mkdir()
    _write_references(directory)
    results = []
    signatures, invariants = {}, {}
    export_hashes = {}
    environment = None
    child_env = dict(
        os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"
    )
    for repetition in range(repetitions):
        order = MODELS if repetition % 2 == 0 else tuple(reversed(MODELS))
        paired = {}
        for model in order:
            target = directory / f"r{repetition + 1}-{model}"
            command = [
                sys.executable,
                "-m",
                "sanvic.model_comparison",
                "--worker",
                model,
                "--weights",
                str((yolox if model == "yolox-s" else nanodet).resolve()),
                "--output-dir",
                str(target.resolve()),
                "--max-forwards",
                str(budget),
            ]
            start = time.perf_counter()
            # No shell; no unbounded captured stdout/stderr. Worker failures/timeouts
            # leave diagnostic files, never a completed parent experiment.
            subprocess.run(command, check=True, timeout=300, env=child_env)
            process_wall = time.perf_counter() - start
            result = json.loads((target / "metrics.json").read_text())
            if result["model"] != model or result["code_sha256"] != fingerprint:
                raise ValueError("Worker model/source mismatch")
            if environment is not None and result["environment"] != environment:
                raise ValueError("Worker environments differ")
            environment = result["environment"]
            signature = [
                {
                    k: row[k]
                    for k in (
                        "session_id",
                        "group_id",
                        "partition",
                        "stream_sha256",
                        "admitted_indices",
                    )
                }
                for row in result["cases"]
            ]
            if signatures and signature != next(iter(signatures.values())):
                raise ValueError(
                    "Models/repetitions did not receive identical frames/admissions"
                )
            signatures[model] = signature
            invariant = {
                k: result[k]
                for k in (
                    "quality",
                    "matched_presence",
                    "prediction_content_sha256",
                    "engine",
                    "policy",
                )
            }
            if model in invariants and invariant != invariants[model]:
                raise ValueError(
                    "Quality/prediction/configuration drift between repetitions"
                )
            invariants[model] = invariant
            evaluations = {}
            for scope in SCOPES:
                with ExitStack() as stack:
                    refs = stack.enter_context(
                        (directory / f"reference-{scope}.jsonl").open("rb")
                    )
                    preds = stack.enter_context(
                        (target / f"predictions-{scope}.jsonl").open("rb")
                    )
                    sessions = (
                        stack.enter_context(
                            new_output(target / f"sessions-{scope}.jsonl")
                        )
                        if scope != "all"
                        else None
                    )
                    evaluation = evaluate_streams(
                        refs,
                        preds,
                        session_report=sessions,
                        partition=scope if sessions else None,
                    )
                if any(evaluation[k] != v for k, v in result["quality"][scope].items()):
                    raise ValueError(
                        "Independent JSONL evaluation disagrees with worker"
                    )
                evaluations[scope] = evaluation
            hashes = {
                s: (e["reference_sha256"], e["prediction_sha256"])
                for s, e in evaluations.items()
            }
            if model in export_hashes and hashes != export_hashes[model]:
                raise ValueError("Validated export content drift between repetitions")
            export_hashes[model] = hashes
            result.update(
                repetition=repetition + 1,
                order=list(order),
                process_wall_seconds_including_startup=process_wall,
                independent_evaluation=evaluations,
            )
            results.append(result)
            paired[model] = target
        comparisons = {}
        for part in PARTITIONS:
            with (
                (paired["yolox-s"] / f"sessions-{part}.jsonl").open("rb") as base,
                (paired["nanodet"] / f"sessions-{part}.jsonl").open("rb") as candidate,
            ):
                comparisons[part] = compare_reports(base, candidate)
        for result in results[-2:]:
            result["paired_comparison"] = comparisons
    if _code_sha256() != fingerprint:
        raise ValueError("Source code changed during comparison")
    result = {
        "schema_version": 1,
        "study": "fixed_model_comparison_v1",
        "completed": True,
        "code_sha256": fingerprint,
        "repetitions": repetitions,
        "independent_quality_samples": False,
        "parameters_selected_on_test": False,
        "timing_scope": "inference includes preprocessing/forward/postprocessing; totals include corpus/render/hash/evaluation; load and warmup separate; process wall includes startup",
        "rss_scope": "isolated process lifetime native peak; includes interpreter, model bytes, DNN, corpus, buffers; not a model-only allocation or hard limit",
        "energy_measured": False,
        "runs": results,
    }
    with new_output(directory / "experiment.json") as sink:
        sink.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--yolox", type=Path)
    parser.add_argument("--nanodet", type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--max-forwards", type=int, default=200)
    parser.add_argument("--worker", choices=MODELS, help=argparse.SUPPRESS)
    parser.add_argument("--weights", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.worker:
            if args.weights is None:
                raise ValueError("Explicit worker weights required")
            run_worker(args.worker, args.weights, args.output_dir, args.max_forwards)
        else:
            if args.yolox is None or args.nanodet is None:
                raise ValueError("Both explicit model paths required")
            run_comparison(
                args.output_dir,
                args.yolox,
                args.nanodet,
                args.repetitions,
                args.max_forwards,
            )
            print(json.dumps({"completed": True, "repetitions": args.repetitions}))
    except (
        ValueError,
        RuntimeError,
        OSError,
        cv2.error,
        subprocess.SubprocessError,
        KeyError,
    ) as exc:
        parser.exit(
            1,
            f"Model comparison: {type(exc).__name__}; no completed comparison announced\n",
        )


if __name__ == "__main__":
    main()
