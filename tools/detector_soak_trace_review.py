"""Offline review of a Windows soak and its linked telemetry trace."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median

from sanvic import detection
from tools.detector_soak_review import _canonical, _unique
from tools.detector_soak_summary import _summarize
from tools.detector_soak_trace import (
    _COUNTERS,
    _MAX_SAMPLES,
    align_intervals,
    performance_coverage,
)

_MAX_BYTES = 8 * 1024**2


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _uint(value, upper=2**63 - 1):
    return type(value) is int and 0 <= value <= upper


def _read(path):
    with path.open("rb") as stream:
        raw = stream.read(_MAX_BYTES + 1)
    _require(len(raw) <= _MAX_BYTES, "Oversized diagnostic report")
    report = json.loads(raw, object_pairs_hook=_unique)
    # Reject NaN/Infinity, even in otherwise unused fields.
    _canonical(report)
    _require(type(report) is dict, "Expected JSON object")
    return raw, report


def _check_samples(samples, statuses):
    _require(type(statuses) is dict and statuses.keys() == _COUNTERS.keys()
             and all(_uint(v, 2**32 - 1) for v in statuses.values()),
             "Invalid counter admission statuses")
    _require(type(samples) is list and len(samples) <= _MAX_SAMPLES,
             "Invalid sample budget")
    previous = 0
    for sample in samples:
        start, end = sample["collect_start_ns"], sample["collect_end_ns"]
        power = sample["power_sample_ns"]
        status = sample["collect_status"]
        values = sample["values"]
        _require(all(_uint(x) for x in (start, end, power))
                 and previous <= start <= end <= power
                 and _uint(status, 2**32 - 1),
                 "Invalid collection clock or status")
        _require(sample["ac_connected"] is None or type(sample["ac_connected"]) is bool,
                 "Invalid AC observation")
        _require(type(values) is dict and values.keys() == _COUNTERS.keys(),
                 "Invalid counter set")
        for key, value in values.items():
            _require(value is None or (
                type(value) in (float, int) and isfinite(value) and value >= 0
                and status == statuses[key] == 0
            ), "Invalid or unavailable counter value")
        previous = power


def _review(soak, trace, digest):
    cost = _summarize(soak, detection)
    _require(soak["environment"]["os"] == "Windows"
             and trace["kind"] == "windows_detector_soak_trace"
             and type(trace["schema_version"]) is int and trace["schema_version"] == 1
             and trace["clock"] == "perf_counter_ns"
             and trace["soak_sha256"] == digest
             and _uint(trace["period_ms"], 5000) and trace["period_ms"] >= 250,
             "Incompatible or unlinked Windows diagnostic")
    rows, blocks, samples = soak["blocks"], trace["blocks"], trace["samples"]
    _require(type(blocks) is list and len(rows) == len(blocks) <= 60
             and 1 <= soak["cycles_per_block"] <= 20 and soak["retention"] == 16,
             "Incompatible trace budget")
    _check_samples(samples, trace["counter_add_status"])
    base = []
    for index, (row, block) in enumerate(zip(rows, blocks, strict=True)):
        start, end = block["start_ns"], block["end_ns"]
        _require(type(block["block"]) is int and block["block"] == index
                 and _uint(start) and _uint(end)
                 and end - start == row["wall_ns"],
                 "Block clock disagrees with soak")
        base.append(dict(block=index, start_ns=start, end_ns=end))
    aligned = align_intervals(base, samples)
    counts = performance_coverage(aligned, samples)
    for block, count in zip(aligned, counts, strict=True):
        block["valid_performance_intervals"] = count
    _require(_canonical(aligned) == _canonical(blocks),
             "Reported interval assignment or coverage disagrees")
    errors, sampler = trace["errors"], trace["sampler"]
    _require(type(errors) is list and all(type(e) is str and e for e in errors)
             and _uint(sampler["thread_cpu_ns"]) and _uint(sampler["wall_ns"]),
             "Invalid sampler record")
    _require(all(trace[k] is None for k in (
        "temperature_c", "detector_core_assignment", "energy_j")),
        "Unsupported physical measurement")
    status = 0 if cost["deterministic"] and cost["memory_available"] else 2
    available = bool(counts) and all(counts) and not errors
    _require(type(trace["soak_exit_code"]) is int and trace["soak_exit_code"] == status
             and trace["telemetry_available"] is available,
             "Inconsistent diagnostic status")
    result = []
    for row, block in zip(rows, aligned, strict=True):
        indices = block["interval_sample_indices"]
        counters = {}
        for key in _COUNTERS:
            values = [samples[i]["values"][key] for i in indices
                      if samples[i]["values"][key] is not None]
            counters[key] = dict(count=len(values), median=median(values) if values else None)
        ac = {sample["ac_connected"] for sample in samples
              if block["start_ns"] <= sample["power_sample_ns"] < block["end_ns"]
              and sample["ac_connected"] is not None}
        result.append(dict(
            block=row["block"],
            mean_inference_ms=1000 * row["inference_wall_seconds"] / row["forwards"],
            cpu_wall_ratio=row["cpu_ns"] / row["wall_ns"],
            bracket_coverage_fraction=block["bracket_coverage_ns"] / row["wall_ns"],
            counters=counters, ac_observations=sorted(ac),
        ))
    return dict(
        soak_sha256=digest, cost=cost, blocks=result,
        sampler=sampler, errors=errors,
        telemetry_available=available, soak_exit_code=status,
        physical_validated=False, causal_attribution=False,
    )


def review(soak_path: Path, trace_path: Path) -> dict:
    """Check internal consistency only, not host authenticity or causal effects."""
    try:
        raw, soak = _read(soak_path)
        _, trace = _read(trace_path)
        return _review(soak, trace, sha256(raw).hexdigest())
    except (KeyError, TypeError, IndexError, OverflowError, RecursionError) as error:
        raise ValueError("Incomplete or invalid linked diagnostic") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("soak", type=Path)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    try:
        result = review(args.soak, args.trace)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
