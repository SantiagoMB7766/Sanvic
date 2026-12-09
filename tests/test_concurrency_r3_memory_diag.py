import importlib
import json
import sys
from pathlib import Path

import pytest


HERE = Path(__file__).resolve().parents[1] / "docs" / "experiments"
sys.path.insert(0, str(HERE))

child = importlib.import_module("concurrency_r3_memory_child")
diag = importlib.import_module("concurrency_r3_memory_diag")


def test_read_numeric_marks_absent_fields_null(tmp_path):
    path = tmp_path / "smaps_rollup"
    path.write_text("Rss:   4 kB\nPss:   3 kB\n")
    values, missing = child._read_numeric(path, {"Rss", "Pss", "Uss"})
    assert values == {"Rss": 4096, "Pss": 3072}
    assert missing == ["Uss"]


def test_snapshot_shape_declares_units():
    assert child.MIB == 1024 * 1024
    assert child.clock_ticks() > 0
    assert child.SMAPS_KEYS >= {"Pss", "Private_Dirty", "Private_Hugetlb"}


def test_quantile_index_is_one_based_and_bounded():
    assert diag.quantile_index(12, 25) == 2
    assert diag.quantile_index(12, 50) == 5
    assert diag.quantile_index(12, 100) == 11
    assert diag.quantile_index(0, 25) == 0


def make_record(phase, parent_pss, child_pss, parent_rss, child_rss, clock=100):
    parent = {"pss": parent_pss, "rss_status": parent_rss}
    for field in diag.MEMORY_FIELDS:
        parent.setdefault(field, None)
    child = {"pss": child_pss, "rss_status": child_rss}
    for field in diag.MEMORY_FIELDS:
        child.setdefault(field, None)
    return {
        "kind": "phase",
        "phase": phase,
        "child_clock_ns": clock,
        "parent_view": {
            "parent": parent,
            "child": child,
            "monotonic": {"before_parent_ns": clock + 10, "after_child_ns": clock + 20},
        },
        "child_snapshot": {**child, "phase": phase, "monotonic_ns": clock},
    }


def make_case(variant, repetition, forwards=4):
    records = [
        diag.combine(make_record("spawn", 100, 50, 200, 80)),
        diag.combine(make_record("slots", 100, 60, 200, 90)),
    ]
    for index in range(forwards):
        record = make_record(f"forward_{index}", 100, 70, 200, 100)
        record["kind"] = "forward"
        records.append(diag.combine(record))
    return {
        "repetition": repetition,
        "variant": variant,
        "scene": "stop",
        "child_pid": 2,
        "supervisor_pid": 1,
        "exitcode": 0,
        "wall_ns": 1_000_000_000,
        "records": records,
        "forwards": [
            {"index": index, "cpu_sec": 0.5 if index == 0 else 0.4,
             "cpu_ticks": 50 if index == 0 else 40, "cold": index == 0,
             "wall_ns": 400_000_000}
            for index in range(forwards)
        ],
        "child_report": {"shared_bgr_bytes": 1000},
        "ipc": {"child_to_parent_bytes": 10, "parent_to_child_bytes": 4,
                "forward_result_bytes": 8, "control_bytes": 2},
        "supervisor": {"cpu_sec": 0.01, "sampling_ns": 1_000_000, "sampling_count": 6,
                       "cpu_ticks": 1, "quantum_ns": 10_000_000},
    }


def test_combine_distinguishes_rss_sum_from_pss_sum():
    record = diag.combine(make_record("slots", 100, 60, 200, 90))
    assert record["combined"] == {
        "pss_sum": 160, "rss_sum": 290, "rss_minus_pss": 130,
        "uss_sum": None, "hwm_sum": None,
    }


def test_summary_reports_medians_and_cpu_per_forward():
    cases = [make_case("worker", repetition) for repetition in range(3)]
    summary = diag.summarize([case for case in cases])
    worker = summary["worker"]
    assert worker["cases"] == 3
    assert worker["phases"]["slots"]["pss"] == 60
    assert worker["cpu_per_forward"]["cold_sec"] == pytest.approx(0.5)
    assert worker["cpu_per_forward"]["warm_sec"] == pytest.approx(0.4)
    assert worker["ipc_median"]["forward_result_bytes"] == 8


def test_quartiles_pick_last_forward_for_100_percent():
    case = make_case("worker", 0, forwards=12)
    points = diag.quartiles(case, 12)
    assert [point["percentile"] for point in points] == [25, 50, 75, 100]
    assert points[-1]["index"] == 11


def test_deltas_are_incremental_and_null_when_missing():
    summary = {
        "bare": {"phases": {"spawn": {"pss": 50}}},
        "imports": {"phases": {"imports": {"pss": 80}}},
        "model": {"phases": {"model": {"pss": 140}}},
        "worker": {"phases": {"slots": {"pss": 150}}},
    }
    result = diag.deltas(summary)
    assert result["imports_delta"] == 30
    assert result["model_delta"] == 60
    assert result["slots_delta"] == 10
    assert result["worker_setup_total"] == 100
    assert diag.deltas({})["imports_delta"] is None


def test_output_is_json_serialisable():
    case = make_case("bare", 0, forwards=0)
    summary = diag.summarize([case])
    payload = json.dumps({"cases": [case], "summary": summary}, allow_nan=False)
    assert "DIAG" not in payload
