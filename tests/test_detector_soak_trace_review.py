"""Corruption and coverage checks on generated diagnostic pairs."""

from hashlib import sha256
import json

import pytest

from sanvic import detection
from test_detector_soak_summary import profile
from tools.detector_soak_trace import _COUNTERS, align_intervals, performance_coverage
from tools.detector_soak_trace_review import review


def pair(tmp_path, *, unavailable=False):
    soak = profile(detection, retention=16)
    soak["environment"]["os"] = "Windows"
    soak_path = tmp_path / "soak.json"
    soak_path.write_text(json.dumps(soak), encoding="utf-8")
    blocks, samples = [], []
    for i, row in enumerate(soak["blocks"]):
        start = i * 4_000_000_000
        blocks.append(dict(block=i, start_ns=start, end_ns=start + row["wall_ns"]))
        for offset in (100_000_000, 600_000_000, 1_100_000_000):
            point = start + offset
            samples.append(dict(
                collect_start_ns=point, collect_end_ns=point + 1,
                power_sample_ns=point + 2, collect_status=0,
                values={key: None if unavailable else 100.0 + i for key in _COUNTERS},
                ac_connected=True,
            ))
    blocks = align_intervals(blocks, samples)
    for block, count in zip(blocks, performance_coverage(blocks, samples), strict=True):
        block["valid_performance_intervals"] = count
    trace = dict(
        kind="windows_detector_soak_trace", schema_version=1,
        soak_sha256=sha256(soak_path.read_bytes()).hexdigest(),
        clock="perf_counter_ns", period_ms=500,
        counter_add_status=dict.fromkeys(_COUNTERS, 0), samples=samples, blocks=blocks,
        sampler=dict(thread_cpu_ns=10, wall_ns=20), errors=[],
        temperature_c=None, detector_core_assignment=None, energy_j=None,
        soak_exit_code=0, telemetry_available=not unavailable,
    )
    trace_path = tmp_path / "trace.json"
    trace_path.write_text(json.dumps(trace), encoding="utf-8")
    return soak_path, trace_path, trace


def test_review_recomputes_clock_and_preserves_counters(tmp_path):
    a, b, _ = pair(tmp_path)
    result = review(a, b)
    assert result["telemetry_available"] and result["cost"]["forwards"] == 12
    assert not result["causal_attribution"] and not result["physical_validated"]
    for i, row in enumerate(result["blocks"]):
        assert row["mean_inference_ms"] == pytest.approx(i * 100)
        assert row["bracket_coverage_fraction"] == pytest.approx(1 / 3)
        assert row["counters"]["processor_performance_pct"] == dict(count=2, median=100 + i)
        assert row["ac_observations"] == [True]


def test_absent_values_are_not_zero_or_success(tmp_path):
    a, b, _ = pair(tmp_path, unavailable=True)
    result = review(a, b)
    assert not result["telemetry_available"]
    assert result["blocks"][0]["counters"]["processor_performance_pct"] == dict(count=0, median=None)


@pytest.mark.parametrize("path,value", [
    (("soak_sha256",), "f" * 64),
    (("blocks", 0, "end_ns"), 3_000_000_001),
    (("blocks", 0, "interval_sample_indices"), [0, 1, 2]),
    (("blocks", 0, "bracket_coverage_ns"), 1),
    (("blocks", 0, "valid_performance_intervals"), True),
    (("samples", 0, "ac_connected"), 1),
    (("samples", 0, "collect_status"), 5),
    (("samples", 0, "values", "processor_performance_pct"), float("nan")),
    (("samples", 1, "collect_start_ns"), 0),
    (("telemetry_available",), False),
    (("soak_exit_code",), 2),
    (("temperature_c",), 65),
])
def test_reject_corrupt_trace(tmp_path, path, value):
    a, b, trace = pair(tmp_path)
    target = trace
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    b.write_text(json.dumps(trace), encoding="utf-8")
    with pytest.raises(ValueError):
        review(a, b)


def test_bytes_link_and_duplicate_key(tmp_path):
    a, b, _ = pair(tmp_path)
    a.write_bytes(a.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="unlinked"):
        review(a, b)
    a, b, _ = pair(tmp_path)
    b.write_text('{"schema_version":1,' + b.read_text(encoding="utf-8")[1:], encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        review(a, b)
