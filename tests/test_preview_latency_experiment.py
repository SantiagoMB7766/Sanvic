import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "docs/experiments/042-preview-latency.py"))
distribution_ns = MODULE["distribution_ns"]
summarize = MODULE["summarize"]
profile_trial = MODULE["profile_trial"]


def test_quantiles_use_nearest_rank_and_preserve_missing():
    assert distribution_ns([]) is None
    assert distribution_ns([3_000_000, 1_000_000, 2_000_000]) == {
        "n": 3, "p50_ms": 2, "p95_ms": 3, "p99_ms": 3, "max_ms": 3,
    }


def test_grouping_does_not_count_absent_detector_as_zero():
    groups = summarize([
        {"frame_total": 10, "detector": 5},
        {"frame_total": 2},
    ])
    assert groups["all"]["frames"] == 2
    assert groups["inferred"]["frames"] == 1
    assert groups["not_inferred"]["frames"] == 1
    assert groups["all"]["stages"]["detector"]["n"] == 1
    assert "detector" not in groups["not_inferred"]["stages"]
    assert summarize([])["all"] == {"frames": 0, "stages": {}}


@pytest.mark.parametrize("kwargs", [
    {"seconds": 0}, {"seconds": True}, {"seconds": 25}, {"threads": True},
    {"threads": 8}, {"profile": "balanced"}, {"detector": "nanodet"},
    {"profile": "invalid"}, {"detector": "invalid"},
])
def test_invalid_arguments(kwargs):
    with pytest.raises(ValueError):
        profile_trial(**kwargs)


def test_real_cli_synthetic_headless_without_model():
    # The experiment deliberately seeds OpenCV; isolate it from other tests.
    script = Path(__file__).resolve().parents[1] / "docs/experiments/042-preview-latency.py"
    result = json.loads(subprocess.check_output(
        [sys.executable, str(script), "--seconds", "1"], text=True, timeout=30,
    ))
    assert result["input_frames"] == 25
    assert result["inferred_frames"] == 0
    assert result["gui"] == "simulated_no_physical_display"
    assert result["groups"]["inferred"]["frames"] == 0
    stages = result["groups"]["not_inferred"]["stages"]
    assert stages["frame_total"]["n"] == 25
    assert stages["source_generation"]["n"] == 25
    assert stages["engine"]["n"] == 25
    assert stages["overlay"]["n"] == 25
    assert "detector" not in stages
    assert result["model_sha256"] is None
