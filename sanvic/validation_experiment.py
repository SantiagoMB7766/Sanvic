"""Grouped validation/test replay of optional brightness compensation."""

import argparse
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import platform
import struct
import time
from typing import TextIO

import cv2
import numpy as np

from .cadence import BurstCadence, BurstSettings
from .cadence_experiment import _code_sha256
from .detection import DetectionSession, YoloXDetector
from .engine import Engine, Settings
from .object_dataset import _write_json, new_output
from .object_evaluation import ObjectEvaluator
from .presence import PresenceEvaluator
from .presence_experiment import (
    _AdmissionOnlyDetector,
    _ReferenceSink,
    _normalize,
    _objects,
)
from .validation_scenarios import (
    FRAMES,
    FPS,
    ValidationCase,
    contrast_ids,
    validate_partition_manifest,
    validation_cases,
    validation_frames,
)


MODES = ("1", "5", "burst")
PROFILES = ("raw", "compensated")
GAP = 1.0
FIXTURE = "drawn_validation_v1"


def _finished() -> PresenceEvaluator:
    evaluator = PresenceEvaluator(max_gap_seconds=GAP)
    evaluator.finish()
    return evaluator


class _Policy:
    """One bounded case replay, using production admission rules."""

    def __init__(self, mode: str):
        self.mode = mode
        self.session = DetectionSession(
            _AdmissionOnlyDetector(),
            max_frames=1,
            max_fps=5 if mode == "burst" else int(mode),
        )
        self.burst = (
            BurstCadence(BurstSettings(max_gap_seconds=GAP))
            if mode == "burst"
            else None
        )
        self.potential = PresenceEvaluator(max_gap_seconds=GAP)
        self.matched = PresenceEvaluator(max_gap_seconds=GAP)
        self.objects = ObjectEvaluator()
        self.indices, self.matched_indices = [], []
        self.runs, self.matched_runs = [], []
        self._tp = 0

    def allow(self, frame: np.ndarray, now: float, status: dict) -> bool:
        eligible = (
            self.burst.allow(now, status["motion"], status["sampled"])
            if self.burst
            else status["sampled"]
        )
        admitted = eligible and self.session.observe(frame, now) is not None
        if self.burst and eligible and not admitted:
            raise ValueError("Burst and downstream peak guard disagree")
        return admitted

    def update(
        self,
        index: int,
        now: float,
        actual: tuple,
        predictions: tuple,
        admitted: bool,
        neural: bool,
    ) -> None:
        if admitted:
            self.indices.append(index)
        run = self.potential.update(index, now, bool(actual), admitted)
        if run is not None:
            self.runs.append(asdict(run))
        if neural:
            self.objects.update(actual, predictions if admitted else ())
            tp = self.objects.summary()["micro"]["true_positives"]
            matched = tp > self._tp
            self._tp = tp
            if matched:
                self.matched_indices.append(index)
            run = self.matched.update(index, now, bool(actual), matched)
            if run is not None:
                self.matched_runs.append(asdict(run))

    def finish(self, neural: bool) -> dict:
        run = self.potential.finish()
        if run is not None:
            self.runs.append(asdict(run))
        if self.session.frames_inferred != len(self.indices) or (
            self.burst and self.burst.admissions != len(self.indices)
        ):
            raise ValueError("Admission counters disagree")
        if neural:
            run = self.matched.finish()
            if run is not None:
                self.matched_runs.append(asdict(run))
        return {
            "admitted_indices": self.indices,
            "presence": self.potential.summary(),
            "runs": self.runs,
            "burst_counters": self.burst.summary()["counters"] if self.burst else None,
            "neural": {
                "matched_indices": self.matched_indices,
                "presence": self.matched.summary(),
                "runs": self.matched_runs,
                "objects": self.objects.summary(),
            }
            if neural
            else None,
        }


def run_validation(
    cases: Sequence[ValidationCase] | None = None,
    *,
    model: Path | None = None,
    max_neural_forwards: int = 240,
    case_report: TextIO | None = None,
    reference_report: TextIO | None = None,
    neural_reference_report: TextIO | None = None,
    prediction_report: TextIO | None = None,
) -> dict:
    """No fitting: two preset profiles, disjoint groups, optional fixed contrast.

    Frame/timestamp hashes reject renamed identical streams. Labels remain
    synthetic and related through one drawing; this does not establish IID data.
    Supplied sinks are provisional until successful return.
    """
    cases = validation_cases() if cases is None else cases
    if (
        not isinstance(cases, Sequence)
        or not 1 <= len(cases) <= 512
        or any(type(c) is not ValidationCase for c in cases)
    ):
        raise ValueError("Expected 1-512 validated corpus cases")
    cases = tuple(cases)
    ids = [c.session_id for c in cases]
    if ids != sorted(set(ids)):
        raise ValueError("Corpus sessions must be sorted and unique")
    if type(max_neural_forwards) is not int or not 1 <= max_neural_forwards <= 1000:
        raise ValueError("Invalid bounded neural budget")
    sinks = [
        s
        for s in (
            case_report,
            reference_report,
            neural_reference_report,
            prediction_report,
        )
        if s is not None
    ]
    if len({id(s) for s in sinks}) != len(sinks):
        raise ValueError("Output sinks must be distinct")
    planned = set(ids) & contrast_ids()
    selected = planned if model is not None else set()
    if model is not None and (not model.is_file() or not selected):
        raise ValueError("A local model and predeclared contrast case are required")
    if model is None and (
        neural_reference_report is not None or prediction_report is not None
    ):
        raise ValueError("Neural outputs require an explicit local model")
    fingerprint = _code_sha256()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    start, cpu = time.perf_counter(), time.process_time()
    detector = YoloXDetector(model) if model is not None else None
    # Initialize native image paths without leaking a corpus frame into a case.
    # These four tiny updates are excluded from Engine.process corpus timings.
    for compensate in (False, True):
        warmup = Engine(
            Settings(compensate_illumination=compensate, max_gap_seconds=GAP)
        )
        warmup.process(np.full((64, 64, 3), 100, dtype=np.uint8), 0)
        warmup.process(np.full((64, 64, 3), 135, dtype=np.uint8), 0.04)
    del warmup
    reference, neural_reference = (
        _ReferenceSink(reference_report),
        _ReferenceSink(neural_reference_report),
    )
    metadata = {
        "fixture": FIXTURE,
        "fps_nominal": FPS,
        "gap_seconds": 1.4,
        "case_specs": [
            {
                **asdict(c),
                "session_id": c.session_id,
                "group_id": c.group_id,
                "partition": c.partition,
            }
            for c in cases
        ],
        "profiles": {
            p: asdict(
                Settings(
                    compensate_illumination=p == "compensated", max_gap_seconds=GAP
                )
            )
            for p in PROFILES
        },
        "policies": {
            "1": {"max_fps": 1},
            "5": {"max_fps": 5},
            "burst": asdict(BurstSettings()),
        },
        "parameters_selected_on_test": False,
        "engine_warmup": "two 64x64 frames per profile; excluded from case metrics",
        "predeclared_neural_subset": sorted(planned),
        "executed_neural_subset": sorted(selected),
        "neural_budget": max_neural_forwards,
    }
    for sink in (reference, neural_reference) if detector else (reference,):
        _write_json(
            sink,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "reference",
                "metadata": {"fixture": FIXTURE},
            },
        )
    if prediction_report is not None:
        _write_json(
            prediction_report,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "predictions",
                "score_floor": 0.4,
                "metadata": {
                    "fixture": FIXTURE,
                    "scope": "union_of_six_policies_on_predeclared_test_subset",
                },
            },
        )
    if case_report is not None:
        _write_json(
            case_report,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "grouped_validation_cases",
                "configuration": metadata,
            },
        )
    potential = {
        (part, p, m): _finished()
        for part in ("validation", "test")
        for p in PROFILES
        for m in MODES
    }
    matched = {key: _finished() for key in potential}
    objects = {key: ObjectEvaluator() for key in potential}
    engine_totals = {
        (part, p): {
            "input_frames": 0,
            "sampled_frames": 0,
            "active_frames": 0,
            "gap_resets": 0,
            "illumination_compensated_frames": 0,
            "cpu_seconds": 0.0,
            "wall_seconds": 0.0,
            "peak_buffer_payload_bytes": 0,
        }
        for part in ("validation", "test")
        for p in PROFILES
    }
    manifests, forwards = [], 0
    for case_number, case in enumerate(cases):
        engines = {
            p: Engine(
                Settings(
                    compensate_illumination=p == "compensated", max_gap_seconds=GAP
                )
            )
            for p in PROFILES
        }
        policies = {(p, m): _Policy(m) for p in PROFILES for m in MODES}
        timing = {p: {"cpu_seconds": 0.0, "wall_seconds": 0.0} for p in PROFILES}
        stream_hash, timestamps = hashlib.sha256(), []
        do_neural = case.session_id in selected
        for index, (now, frame) in enumerate(validation_frames(case)):
            timestamps.append(now)
            stream_hash.update(struct.pack("!d", now))
            stream_hash.update(memoryview(frame))
            actual = case.reference(index)
            row = {
                "kind": "frame",
                "session_id": case.session_id,
                "frame_index": index,
                "objects": _objects(actual),
            }
            _write_json(reference, row)
            if do_neural:
                _write_json(neural_reference, row)
            admitted = {}
            order = (
                PROFILES
                if (index + case_number) % 2 == 0
                else tuple(reversed(PROFILES))
            )
            for profile in order:
                c, w = time.process_time(), time.perf_counter()
                status = engines[profile].process(frame, now)
                timing[profile]["cpu_seconds"] += time.process_time() - c
                timing[profile]["wall_seconds"] += time.perf_counter() - w
                for mode in MODES:
                    admitted[profile, mode] = policies[profile, mode].allow(
                        frame, now, status
                    )
            predictions = ()
            if do_neural and any(admitted.values()):
                if forwards >= max_neural_forwards:
                    raise RuntimeError(
                        "Neural budget exhausted; no completed validation"
                    )
                forwards += 1
                predictions = _normalize(detector.detect(frame), frame)
                if prediction_report is not None:
                    items = [
                        {**item, "score": p.score}
                        for item, p in zip(
                            _objects(tuple(p.object for p in predictions)), predictions
                        )
                    ]
                    _write_json(
                        prediction_report,
                        {
                            "kind": "frame",
                            "session_id": case.session_id,
                            "frame_index": index,
                            "objects": items,
                        },
                    )
            for key, policy in policies.items():
                policy.update(index, now, actual, predictions, admitted[key], do_neural)
        if len(timestamps) != FRAMES:
            raise ValueError("Incomplete corpus case")
        manifest = {
            "session_id": case.session_id,
            "group_id": case.group_id,
            "partition": case.partition,
            "stream_sha256": stream_hash.hexdigest(),
        }
        manifests.append(manifest)
        # Validate all accumulated registrations, including rendered-byte leakage.
        validate_partition_manifest(manifests)
        results = {p: {} for p in PROFILES}
        for (profile, mode), policy in policies.items():
            row = policy.finish(do_neural)
            results[profile][mode] = row
            aggregate_key = (case.partition, profile, mode)
            potential[aggregate_key].merge(policy.potential)
            if do_neural:
                matched[aggregate_key].merge(policy.matched)
                objects[aggregate_key].merge(policy.objects)
        for profile in PROFILES:
            metrics = engines[profile].stats()
            totals = engine_totals[case.partition, profile]
            for key in totals:
                if key == "peak_buffer_payload_bytes":
                    totals[key] = max(totals[key], metrics[key])
                else:
                    totals[key] += timing[profile].get(key, metrics.get(key, 0))
        if case_report is not None:
            _write_json(
                case_report,
                {
                    "kind": "case",
                    **manifest,
                    "spec": asdict(case),
                    "timestamps": timestamps,
                    "profiles": results,
                    "engine": {p: engines[p].stats() | timing[p] for p in PROFILES},
                },
            )
    _write_json(reference, {"kind": "end", "records": len(cases) * FRAMES})
    if detector:
        _write_json(
            neural_reference, {"kind": "end", "records": len(selected) * FRAMES}
        )
    if prediction_report is not None:
        _write_json(prediction_report, {"kind": "end", "records": forwards})
    if fingerprint != _code_sha256():
        raise ValueError("Source code changed during validation")
    partitions = validate_partition_manifest(manifests)
    result = {
        "schema_version": 1,
        "configuration": metadata,
        "case_count": len(cases),
        "code_sha256": fingerprint,
        "reference_sha256": reference.digest.hexdigest(),
        "partition_manifest": manifests,
        "partition_checks": partitions,
        "independent_quality_samples": False,
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "opencv": cv2.__version__,
            "os": platform.system(),
            "architecture": platform.machine(),
            "opencv_threads": cv2.getNumThreads(),
            "opencl": cv2.ocl.useOpenCL(),
        },
        "partitions": {
            part: {
                p: {
                    "engine": engine_totals[part, p],
                    "policies": {
                        m: {
                            "admission": potential[part, p, m].summary(),
                            "neural": {
                                "presence": matched[part, p, m].summary(),
                                "objects": objects[part, p, m].summary(),
                            }
                            if objects[part, p, m].frames
                            else None,
                        }
                        for m in MODES
                    },
                }
                for p in PROFILES
            }
            for part in ("validation", "test")
        },
        "neural": {
            "enabled": detector is not None,
            "model": detector.metadata() if detector else None,
            "unique_forward_attempts": forwards,
            "reference_sha256": neural_reference.digest.hexdigest()
            if detector
            else None,
            "policy_neural_timings_comparable": False,
        },
        "resources": {
            "wall_seconds": time.perf_counter() - start,
            "cpu_seconds": time.process_time() - cpu,
            "engine_timing_scope": "Engine.process only, including JPEG; alternating profile order; excludes neural/evaluation/hash",
            "total_timing_scope": "shared study, not per-policy inference cost; not energy or RSS",
        },
    }
    if case_report is not None:
        _write_json(
            case_report,
            {
                "kind": "end",
                "cases": len(cases),
                "reference_sha256": result["reference_sha256"],
                "code_sha256": fingerprint,
            },
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--max-neural-forwards", type=int, default=240)
    args = parser.parse_args()
    try:
        args.output_dir.mkdir()
        with ExitStack() as stack:
            cases = stack.enter_context(new_output(args.output_dir / "cases.jsonl"))
            reference = stack.enter_context(
                new_output(args.output_dir / "reference.jsonl")
            )
            neural_reference = (
                stack.enter_context(
                    new_output(args.output_dir / "neural-reference.jsonl")
                )
                if args.model
                else None
            )
            predictions = (
                stack.enter_context(new_output(args.output_dir / "predictions.jsonl"))
                if args.model
                else None
            )
            report = stack.enter_context(
                new_output(args.output_dir / "experiment.json")
            )
            result = run_validation(
                model=args.model,
                max_neural_forwards=args.max_neural_forwards,
                case_report=cases,
                reference_report=reference,
                neural_reference_report=neural_reference,
                prediction_report=predictions,
            )
            report.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
        print(
            json.dumps(
                {
                    "completed": True,
                    "case_count": result["case_count"],
                    "neural_forwards": result["neural"]["unique_forward_attempts"],
                }
            )
        )
    except (ValueError, RuntimeError, OSError, cv2.error) as exc:
        parser.exit(
            1, f"Grouped validation: {type(exc).__name__}; no completed run announced\n"
        )


if __name__ == "__main__":
    main()
