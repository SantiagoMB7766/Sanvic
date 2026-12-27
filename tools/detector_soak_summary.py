"""Descriptive comparison of two trusted local v1 soak reports, no model loading."""

from dataclasses import asdict
from math import isfinite
import re
from statistics import median

from sanvic import detection, nanodet
from tools.detector_soak import _validate


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("Incompatible or inconsistent detector soak reports")


def _digest(value: object, size: int = 64) -> bool:
    return type(value) is str and re.fullmatch(f"[0-9a-f]{{{size}}}", value) is not None


def _rss(report: dict, rows: list[dict]) -> tuple[list[int], list[int]]:
    """Check all measurements once. Load samples do not enter block statistics."""
    current, peak = [], []
    available = True
    samples = [report["memory_before_load"], report["memory_after_load"]]
    samples.extend(row["memory"] for row in rows)
    for i, memory in enumerate(samples):
        status = memory["status"]
        _require(status in ("available", "unavailable", "invalid_native_measurement")
                 and type(memory["method"]) is str and bool(memory["method"].strip()))
        available &= status == "available"
        for key, values in (("current_resident_bytes", current), ("peak_resident_bytes", peak)):
            value = memory[key]
            if value is not None:
                _require(status == "available" and type(value) is int and value > 0)
                if i >= 2:
                    values.append(value)
    _require(report["memory_available"] is available)
    return current, peak


def _summarize(report: dict, adapter) -> dict:
    model = report["model"]
    _require(
        report["kind"] == "synthetic_detector_soak"
        and type(report["schema_version"]) is int
        and report["schema_version"] == 1
        and report["verified_local_adapter"] is True
        and report["source"] == "generated_black_stop_shifted_stop"
        and report["generated_clock"] is True
        and report["physical_validated"] is False
        and report["semantic_accuracy_validated"] is False
        and model["model_id"] == adapter.MODEL_ID
        and model["model_sha256"] == adapter.MODEL_SHA256
        and model["model_size_bytes"] == adapter.MODEL_SIZE_BYTES
        and model["backend"] == "opencv_cpu"
        and model["settings"] == asdict(detection.DetectionSettings())
    )
    rev, env = report["revision"], report["environment"]
    _require(
        _digest(rev["sha"], 40)
        and rev["tracked_changes"] is False
        and rev["untracked_files"] is False
        and env["opencl"] is False
        and type(env["opencv_threads"]) is int
        and env["opencv_threads"] == 1
        and all(
            type(env[k]) is str and env[k]
            for k in ("os", "architecture", "python", "numpy", "opencv")
        )
    )
    inputs = report["inputs_sha256"]
    _require(
        type(inputs) is list
        and len(inputs) == 3
        and all(_digest(d) for d in inputs)
        and len(set(inputs)) == 3
        and report["input_payload_bytes"] == 3 * 640 * 640 * 3
    )
    rows = report["blocks"]
    _require(type(rows) is list)
    cycles, retention = report["cycles_per_block"], report["retention"]
    _validate(len(rows), cycles, retention)
    batch = 3 * cycles
    total = len(rows) * batch
    _require(
        all(
            type(report[k]) is int and report[k] == total
            for k in ("forwards", "rate_limited")
        )
    )
    wall = cpu = detections = 0
    latency = []
    reference = rows[0]["output_sha256"]
    deterministic = True
    counts_by_digest: dict[str, int] = {}
    for i, row in enumerate(rows):
        seen = (i + 1) * batch
        retained = min(seen, retention)
        expected = dict(
            block=i,
            forwards=batch,
            rate_limited=batch,
            retained=retained,
            evicted=seen - retained,
        )
        _require(all(type(row[k]) is int and row[k] == v for k, v in expected.items()))
        _require(_digest(row["output_sha256"]))
        match = row["output_sha256"] == reference
        _require(row["matches_first"] is match)
        deterministic &= match
        _require(
            type(row["wall_ns"]) is int
            and row["wall_ns"] > 0
            and row["wall_ns"] < 2**63
            and type(row["cpu_ns"]) is int
            and 0 <= row["cpu_ns"] < 2**63
            and type(row["detections"]) is int
            and 0 <= row["detections"] <= batch * model["settings"]["max_detections"]
        )
        _require(
            counts_by_digest.setdefault(row["output_sha256"], row["detections"])
            == row["detections"]
        )
        seconds = row["inference_wall_seconds"]
        _require(
            type(seconds) in (float, int)
            and isfinite(seconds)
            and 0 <= seconds <= row["wall_ns"] / 1e9 + 1e-6
        )
        wall += row["wall_ns"]
        cpu += row["cpu_ns"]
        detections += row["detections"]
        latency.append(1000 * seconds / batch)
    _require(report["deterministic_outputs"] is deterministic)
    current, peak = _rss(report, rows)
    # Disjoint first/last windows, including warm-up. Never impute missing RSS.
    width = min(10, len(rows) // 2)
    complete = (
        len(current) == len(rows) and len({r["memory"]["method"] for r in rows}) == 1
    )
    return dict(
        model_id=model["model_id"],
        forwards=total,
        detections=detections,
        deterministic=deterministic,
        block_wall_s=wall / 1e9,
        cpu_s=cpu / 1e9,
        forwards_per_s=total * 1e9 / wall,
        mean_inference_ms=sum(latency) / len(rows),
        p95_block_mean_ms=sorted(latency)[(95 * len(rows) - 1) // 100],
        memory_available=report["memory_available"],
        rss_samples=len(current),
        rss_window_blocks=width,
        rss_median_delta_bytes=median(current[-width:]) - median(current[:width])
        if complete
        else None,
        peak_bytes=max(peak, default=None),
        peak_samples=len(peak),
    )


def compare_soaks(yolox: dict, nano: dict) -> tuple[dict, dict]:
    """Require matching recorded conditions. Caller verifies provenance and host.

    Deliberately keep divergent outputs and missing memory visible. No winner,
    leak threshold, throughput guarantee or semantic equivalence is inferred.
    """
    try:
        first = _summarize(yolox, detection)
        second = _summarize(nano, nanodet)
        for key in (
            "inputs_sha256",
            "revision",
            "environment",
            "retention",
            "cycles_per_block",
            "forwards",
        ):
            _require(yolox[key] == nano[key])
        return first, second
    except (KeyError, TypeError, IndexError, OverflowError) as error:
        raise ValueError("Incomplete detector soak profile") from error
