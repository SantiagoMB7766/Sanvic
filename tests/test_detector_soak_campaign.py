"""Generated checks; no subprocess inference, models, Windows or PDH required."""

from copy import deepcopy
from pathlib import Path
from subprocess import TimeoutExpired

import pytest

from tools import detector_soak_campaign as campaign


def profiles():
    revision = dict(sha="1" * 40, tracked_changes=False, untracked_files=False)
    report = dict(revision=revision, environment={"os": "Windows"}, inputs_sha256=["a"],
                  blocks=[{"output_sha256": "b"} for _ in range(3)],
                  cycles_per_block=2, retention=16, forwards=18)
    return [
        dict(mode=mode, plan="plan", report=deepcopy(report),
             cost={"mean_inference_ms": cost})
        for mode, cost in zip(campaign._SHORT_ORDER, (300, 330, 320, 310), strict=True)
    ]


def test_abba_comparison_retains_all_four_runs():
    result = campaign.summarize_short(profiles())
    assert result["control_ms"] == [300, 310]
    assert result["trace_ms"] == [330, 320]
    assert result["relative_median_delta"] == pytest.approx(325 / 305 - 1)
    assert result["forwards"] == 72 and not result["causal_attribution"]


@pytest.mark.parametrize("key,value", [
    ("mode", "control"), ("plan", "different"),
])
def test_changed_mode_or_plan_rejected(key, value):
    values = profiles()
    values[1][key] = value
    with pytest.raises(ValueError):
        campaign.summarize_short(values)


@pytest.mark.parametrize("key,value", [
    ("forwards", 17), ("inputs_sha256", ["other"]),
    ("blocks", [{"output_sha256": "c"}] * 3),
    ("environment", {"os": "Linux"}), ("cycles_per_block", 1),
])
def test_incompatible_inputs_rejected(key, value):
    values = profiles()
    values[1]["report"][key] = value
    with pytest.raises(ValueError):
        campaign.summarize_short(values)


def test_power_plan_guid_ignores_localized_name(monkeypatch):
    class Response:
        stdout = b"GUID: 381b4222-f694-41f0-9685-ff5bb260df2e (Equilibrado)"
    monkeypatch.setattr(campaign.subprocess, "run", lambda *a, **k: Response())
    assert campaign._power_plan() == "381b4222-f694-41f0-9685-ff5bb260df2e"
    Response.stdout = b"Unknown"
    with pytest.raises(ValueError):
        campaign._power_plan()


def test_timeout_stops_before_reading_or_starting_next_process(tmp_path, monkeypatch):
    revision = profiles()[0]["report"]["revision"]
    monkeypatch.setattr(campaign, "checkout_revision", lambda: revision)
    monkeypatch.setattr(campaign, "_power_plan", lambda: "plan")
    calls = []

    def fail(command, **kwargs):
        calls.append((command, kwargs))
        raise TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(campaign.subprocess, "run", fail)
    with pytest.raises(TimeoutExpired):
        campaign._run(tmp_path / "run", Path("model"), "trace", 3, 2, revision, "plan")
    assert len(calls) == 1 and calls[0][1]["timeout"] == 180
    assert "--period-ms" in calls[0][0]
    assert calls[0][1]["env"]["OMP_NUM_THREADS"] == "1"
