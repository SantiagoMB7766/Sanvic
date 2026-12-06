from unittest.mock import patch

import pytest

from sanvic.benchmark import benchmark, run_trial, summarize


def test_trial_and_buffer_bound():
    fixed = run_trial("fixed", 12)
    adaptive = run_trial("adaptive", 12)
    assert fixed["input_frames"] == adaptive["input_frames"] == 300
    assert fixed["sampled_frames"] == 300
    assert 0 < adaptive["sampled_frames"] < fixed["sampled_frames"]
    for result in (fixed, adaptive):
        assert result["peak_buffer_payload_bytes"] <= 8 * 1024 * 1024
        assert result["cpu_seconds"] >= 0
        assert result["wall_seconds"] > 0
        assert result["peak_rss_bytes"] is None or result["peak_rss_bytes"] > 0


def test_isolated_benchmark_smoke():
    result = benchmark(seconds=1, repeats=1)
    assert len(result["trials"]) == 2
    assert result["schema_version"] == 1
    assert result["summary"]["fixed"]["sample_fraction"]["median"] == 1


def test_balanced_order_and_missing_rss():
    calls = []

    def fake(mode, seconds):
        calls.append(mode)
        return {
            "mode": mode, "cpu_seconds": 1, "wall_seconds": 2,
            "peak_rss_bytes": None, "peak_buffer_payload_bytes": 100,
            "sample_fraction": 0.5, "throughput_input_fps": 50,
        }

    with patch("sanvic.benchmark._isolated_trial", side_effect=fake):
        result = benchmark(seconds=1, repeats=2)
    assert calls == ["fixed", "adaptive", "adaptive", "fixed"]
    assert result["summary"]["adaptive"]["peak_rss_bytes"] is None
    assert result["summary"]["fixed"]["cpu_seconds"]["n"] == 2


@pytest.mark.parametrize("seconds,repeats", [(0, 1), (121, 1), (float("nan"), 1), (1, 0), (1, 21)])
def test_invalid_benchmark_parameters(seconds, repeats):
    with pytest.raises(ValueError):
        benchmark(seconds, repeats)


def test_empty_summary():
    assert summarize([])["fixed"]["cpu_seconds"] is None


def test_unknown_mode():
    with pytest.raises(ValueError):
        run_trial("invalid", 1)
