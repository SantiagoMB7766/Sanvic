"""Bounded temporal coverage sweep; optional shared neural contrast, no downloads."""

import argparse
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import platform
import time
from typing import TextIO

import cv2
import numpy as np

from .cadence import BurstCadence, BurstSettings
from .cadence_experiment import _code_sha256
from .detection import DetectionSession, YoloXDetector
from .engine import Engine, Settings
from .object_dataset import _write_json, new_output
from .object_evaluation import Box, ObjectBox, ObjectEvaluator, ObjectPrediction
from .presence import PresenceEvaluator
from .scenarios import (
    SCENARIO_FRAMES,
    Scenario,
    neural_subset,
    scenario_frames,
    scenarios,
)
from .synthetic import OBJECT_FPS


MODES = ("1", "5", "burst")
FIXTURE = "drawn_presence_v1"


class _AdmissionOnlyDetector:
    """Reuse DetectionSession's exact fixed admission rule without a neural net.

    Its frames_inferred counter is an internal admission counter in this study;
    never export its observations as predictions or claim these are forwards.
    """

    def detect(self, frame: np.ndarray) -> tuple:
        return ()

    def metadata(self) -> dict:
        return {"kind": "admission_only_no_neural_forward"}


class _ReferenceSink:
    def __init__(self, sink: TextIO | None):
        self.sink, self.digest = sink, hashlib.sha256()

    def write(self, text: str) -> int:
        self.digest.update(text.encode("utf-8"))
        return self.sink.write(text) if self.sink is not None else len(text)


def _finished_presence() -> PresenceEvaluator:
    result = PresenceEvaluator()
    result.finish()
    return result


def _objects(items: tuple[ObjectBox, ...]) -> list[dict]:
    return [
        {"class_id": o.class_id, "box": list(asdict(o.box).values())} for o in items
    ]


def _normalize(detections: tuple, frame: np.ndarray) -> tuple[ObjectPrediction, ...]:
    height, width = frame.shape[:2]
    return tuple(
        ObjectPrediction(
            ObjectBox(
                d.class_id,
                Box(
                    d.box_xyxy[0] / width,
                    d.box_xyxy[1] / height,
                    d.box_xyxy[2] / width,
                    d.box_xyxy[3] / height,
                ),
            ),
            d.score,
        )
        for d in detections
    )


def run_sweep(
    cases: Sequence[Scenario] | None = None,
    *,
    model: Path | None = None,
    max_neural_forwards: int = 160,
    case_report: TextIO | None = None,
    reference_report: TextIO | None = None,
    prediction_report: TextIO | None = None,
    neural_reference_report: TextIO | None = None,
) -> dict:
    """Return only on complete validation; supplied sinks are provisional.

    One engine per case feeds all policies. Model output for a frame is shared
    by the policies admitting it, so timings cannot compare neural policy cost.
    Frames/annotations are streamed, with bounded per-case admission/index lists.
    """
    cases = scenarios() if cases is None else cases
    if not isinstance(cases, Sequence) or not 1 <= len(cases) <= 512:
        raise ValueError("Expected a bounded sequence of 1-512 scenarios")
    if any(not isinstance(case, Scenario) for case in cases):
        raise ValueError("Expected validated scenarios")
    cases = tuple(cases)
    ids = [case.session_id for case in cases]
    if ids != sorted(set(ids)):
        raise ValueError("Scenarios must have unique, sorted session IDs")
    if type(max_neural_forwards) is not int or not 1 <= max_neural_forwards <= 1000:
        raise ValueError("Neural forward budget must be an integer in [1,1000]")
    sinks = [
        s
        for s in (
            case_report,
            reference_report,
            prediction_report,
            neural_reference_report,
        )
        if s is not None
    ]
    if len({id(s) for s in sinks}) != len(sinks):
        raise ValueError("Output sinks must be distinct")
    selected = set(ids) & neural_subset() if model is not None else set()
    if model is not None and (not model.is_file() or not selected):
        raise ValueError(
            "Provide a local model and at least one predeclared contrast case"
        )
    if (
        prediction_report is not None or neural_reference_report is not None
    ) and model is None:
        raise ValueError("Neural predictions require an explicit local model")
    fingerprint = _code_sha256()
    start, cpu = time.perf_counter(), time.process_time()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    detector = YoloXDetector(model) if model is not None else None
    model_metadata = detector.metadata() if detector is not None else None
    configuration = {
        "fixture": FIXTURE,
        "fps": OBJECT_FPS,
        "frames_per_case": SCENARIO_FRAMES,
        "cases": [asdict(c) for c in cases],
        "predeclared_neural_subset_ids": sorted(set(ids) & neural_subset()),
        "neural_subset_ids": sorted(selected),
        "neural_budget": max_neural_forwards,
        "engine": asdict(Settings()),
        "policies": {
            "1": {"max_fps": 1},
            "5": {"max_fps": 5},
            "burst": asdict(BurstSettings()),
        },
    }
    reference = _ReferenceSink(reference_report)
    neural_reference = _ReferenceSink(neural_reference_report)
    _write_json(
        reference,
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
                    "model": model_metadata,
                    "scope": "union_of_admitted_frames_on_predeclared_subset",
                    "subset_ids": sorted(selected),
                },
            },
        )
    if detector is not None:
        _write_json(
            neural_reference,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "reference",
                "metadata": {"fixture": FIXTURE, "subset_ids": sorted(selected)},
            },
        )
    if case_report is not None:
        _write_json(
            case_report,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "presence_sweep_cases",
                "configuration": configuration,
            },
        )
    totals = {m: _finished_presence() for m in MODES}
    neural_totals = {m: _finished_presence() for m in MODES}
    object_totals = {m: ObjectEvaluator() for m in MODES}
    groups: dict[str, dict[str, PresenceEvaluator]] = {}
    forwards = records = peak_payload = 0
    for case in cases:
        engine = Engine(Settings())
        sessions = {
            m: DetectionSession(
                _AdmissionOnlyDetector(),
                max_frames=1,
                max_fps=5 if m == "burst" else int(m),
            )
            for m in MODES
        }
        burst = BurstCadence()
        presence = {m: PresenceEvaluator() for m in MODES}
        detected_presence = {m: PresenceEvaluator() for m in MODES}
        quality = {m: ObjectEvaluator() for m in MODES}
        previous_tp = dict.fromkeys(MODES, 0)
        indices = {m: [] for m in MODES}
        matched_indices = {m: [] for m in MODES}
        runs, detected_runs = {}, {}
        for index, (timestamp, frame) in enumerate(scenario_frames(case)):
            actual = case.reference(index)
            reference_row = {
                "kind": "frame",
                "session_id": case.session_id,
                "frame_index": index,
                "objects": _objects(actual),
            }
            _write_json(reference, reference_row)
            if case.session_id in selected:
                _write_json(neural_reference, reference_row)
            status = engine.process(frame, timestamp)
            admitted = {
                m: (
                    sessions[m].observe(frame, timestamp) is not None
                    if status["sampled"]
                    else False
                )
                for m in ("1", "5")
            }
            admitted["burst"] = burst.allow(
                timestamp, status["motion"], status["sampled"]
            )
            if (
                admitted["burst"]
                and sessions["burst"].observe(frame, timestamp) is None
            ):
                raise ValueError("Burst and downstream peak guard disagree")
            predictions = ()
            if case.session_id in selected and any(admitted.values()):
                if forwards >= max_neural_forwards:
                    raise RuntimeError(
                        "Neural budget exhausted; no complete sweep produced"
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
                records += 1
            for mode in MODES:
                if admitted[mode]:
                    indices[mode].append(index)
                run = presence[mode].update(
                    index, timestamp, bool(actual), admitted[mode]
                )
                if run is not None:
                    runs[mode] = asdict(run) | {
                        "first_observation_delay_seconds": run.first_observation_delay_seconds
                    }
                if case.session_id in selected:
                    quality[mode].update(actual, predictions if admitted[mode] else ())
                    tp = quality[mode].summary()["micro"]["true_positives"]
                    matched = tp > previous_tp[mode]
                    previous_tp[mode] = tp
                    if matched:
                        matched_indices[mode].append(index)
                    run = detected_presence[mode].update(
                        index, timestamp, bool(actual), matched
                    )
                    if run is not None:
                        detected_runs[mode] = asdict(run) | {
                            "first_observation_delay_seconds": run.first_observation_delay_seconds
                        }
        if engine.frames != SCENARIO_FRAMES:
            raise ValueError("Incomplete scenario stream")
        peak_payload = max(peak_payload, engine.peak_bytes)
        group = f"{case.background}-d{case.duration_frames:02}"
        if group not in groups:
            groups[group] = {m: _finished_presence() for m in MODES}
        group_totals = groups[group]
        for mode in MODES:
            presence[mode].finish()
            totals[mode].merge(presence[mode])
            group_totals[mode].merge(presence[mode])
            if case.session_id in selected:
                detected_presence[mode].finish()
                neural_totals[mode].merge(detected_presence[mode])
                object_totals[mode].merge(quality[mode])
        if any(
            p.runs != 1 or p.positive_frames != case.duration_frames
            for p in presence.values()
        ):
            raise ValueError("Scenario labels disagree with expected presence")
        if (
            any(len(indices[m]) != sessions[m].frames_inferred for m in MODES)
            or len(indices["burst"]) != burst.admissions
        ):
            raise ValueError("Admission counters disagree")
        if case_report is not None:
            _write_json(
                case_report,
                {
                    "kind": "case",
                    "session_id": case.session_id,
                    "scenario": asdict(case),
                    "sampled_frames": engine.samples,
                    "admission_observation": {
                        m: {
                            "presence": presence[m].summary(),
                            "run": runs[m],
                            "admitted_indices": indices[m],
                        }
                        for m in MODES
                    },
                    "burst_counters": burst.summary()["counters"],
                    "neural": {
                        m: {
                            "presence": detected_presence[m].summary(),
                            "run": detected_runs[m],
                            "matched_indices": matched_indices[m],
                            "objects": quality[m].summary(),
                        }
                        for m in MODES
                    }
                    if case.session_id in selected
                    else None,
                },
            )
    _write_json(reference, {"kind": "end", "records": len(cases) * SCENARIO_FRAMES})
    if prediction_report is not None:
        _write_json(prediction_report, {"kind": "end", "records": records})
    if detector is not None:
        _write_json(
            neural_reference,
            {"kind": "end", "records": len(selected) * SCENARIO_FRAMES},
        )
    if _code_sha256() != fingerprint:
        raise ValueError("Source code changed during sweep")
    result = {
        "schema_version": 1,
        "configuration": configuration,
        "code_sha256": fingerprint,
        "reference_sha256": reference.digest.hexdigest(),
        "case_count": len(cases),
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
        "admission_observation": {m: totals[m].summary() for m in MODES},
        "groups": {
            g: {m: v.summary() for m, v in modes.items()}
            for g, modes in sorted(groups.items())
        },
        "neural": {
            "enabled": detector is not None,
            "model": model_metadata,
            "reference_sha256": neural_reference.digest.hexdigest()
            if detector
            else None,
            "shared_unique_forward_attempts": forwards,
            "prediction_records": records,
            "policy_timings_comparable": False,
            "matched_detection_presence": {m: neural_totals[m].summary() for m in MODES}
            if detector
            else None,
            "objects": {m: object_totals[m].summary() for m in MODES}
            if detector
            else None,
        },
        "resources": {
            "wall_seconds": time.perf_counter() - start,
            "cpu_seconds": time.process_time() - cpu,
            "peak_engine_payload_bytes": peak_payload,
            "timing_scope": "whole_shared_study_including_model_load; not per_policy; not energy_or_RSS",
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
    parser.add_argument(
        "--model", type=Path, help="Explicit approved local ONNX; no downloads"
    )
    parser.add_argument("--max-neural-forwards", type=int, default=160)
    args = parser.parse_args()
    try:
        args.output_dir.mkdir()
        with ExitStack() as stack:
            cases = stack.enter_context(new_output(args.output_dir / "cases.jsonl"))
            reference = stack.enter_context(
                new_output(args.output_dir / "reference.jsonl")
            )
            predictions = (
                stack.enter_context(new_output(args.output_dir / "predictions.jsonl"))
                if args.model
                else None
            )
            neural_reference = (
                stack.enter_context(
                    new_output(args.output_dir / "neural-reference.jsonl")
                )
                if args.model
                else None
            )
            report = stack.enter_context(
                new_output(args.output_dir / "experiment.json")
            )
            result = run_sweep(
                model=args.model,
                max_neural_forwards=args.max_neural_forwards,
                case_report=cases,
                reference_report=reference,
                prediction_report=predictions,
                neural_reference_report=neural_reference,
            )
            report.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
        print(
            json.dumps(
                {
                    "completed": True,
                    "case_count": result["case_count"],
                    "neural_forwards": result["neural"][
                        "shared_unique_forward_attempts"
                    ],
                }
            )
        )
    except (ValueError, RuntimeError, OSError, cv2.error) as exc:
        parser.exit(
            1, f"Presence sweep: {type(exc).__name__}; no completed sweep announced\n"
        )


if __name__ == "__main__":
    main()
