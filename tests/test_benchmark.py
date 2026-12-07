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
    assert result["environment"]["opencv_threads_requested"] == 1
    assert all(
        trial["opencv_threads_reported"] == result["environment"]["opencv_threads_reported"]
        for trial in result["trials"]
    )


def test_balanced_order_and_missing_rss():
    calls = []

    def fake(mode, seconds):
        calls.append(mode)
        return {
            "mode": mode,
            "opencv_threads_reported": 8 if mode == "fixed" else 4,
            "opencl": False,
            "cpu_seconds": 1,
            "wall_seconds": 2,
            "peak_rss_bytes": None,
            "peak_buffer_payload_bytes": 100,
            "sample_fraction": 0.5,
            "throughput_input_fps": 50,
        }

    with patch("sanvic.benchmark._isolated_trial", side_effect=fake):
        result = benchmark(seconds=1, repeats=2)
    assert calls == ["fixed", "adaptive", "adaptive", "fixed"]
    assert result["environment"]["opencv_threads_reported"] is None
    assert result["environment"]["opencl"] is False
    assert result["summary"]["adaptive"]["peak_rss_bytes"] is None
    assert result["summary"]["fixed"]["cpu_seconds"]["n"] == 2


def test_trial_reports_backend_value_after_applying_request():
    with (
        patch("sanvic.benchmark.cv2.setNumThreads") as configure,
        patch("sanvic.benchmark.cv2.getNumThreads", return_value=8),
    ):
        result = run_trial("adaptive", 1)
    configure.assert_called_once_with(1)
    assert result["opencv_threads_reported"] == 8


@pytest.mark.parametrize(
    "seconds,repeats", [(0, 1), (121, 1), (float("nan"), 1), (1, 0), (1, 21)]
)
def test_invalid_benchmark_parameters(seconds, repeats):
    with pytest.raises(ValueError):
        benchmark(seconds, repeats)


def test_empty_summary():
    assert summarize([])["fixed"]["cpu_seconds"] is None


def test_unknown_mode():
    with pytest.raises(ValueError):
        run_trial("invalid", 1)


def test_boolean_repetition_count_is_not_accepted():
    with pytest.raises(ValueError):
        benchmark(1, True)


def test_existing_benchmark_report_fails_before_launching_workers(
    monkeypatch, capsys, tmp_path
):
    import sys
    from sanvic.benchmark import main

    report = tmp_path / "report.json"
    report.write_text("previous results")
    monkeypatch.setattr(sys, "argv", ["benchmark", "--report", str(report)])
    with patch("sanvic.benchmark.benchmark") as work:
        with pytest.raises(SystemExit):
            main()
    work.assert_not_called()
    assert report.read_text() == "previous results"
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("result", [None, {"cpu_seconds": float("inf")}])
def test_failed_benchmark_does_not_publish_partial_report(
    monkeypatch, capsys, tmp_path, result
):
    import sys
    from sanvic.benchmark import main

    report = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["benchmark", "--report", str(report)])
    options = (
        {"side_effect": ValueError("worker failure")}
        if result is None
        else {"return_value": result}
    )
    with patch("sanvic.benchmark.benchmark", **options):
        with pytest.raises(SystemExit):
            main()
    assert capsys.readouterr().out == ""
    assert not list(tmp_path.iterdir())


def test_benchmark_cli_publishes_complete_json(monkeypatch, capsys, tmp_path):
    import json
    import sys
    from sanvic.benchmark import main

    report = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["benchmark", "--worker", "fixed", "--seconds", "1", "--report", str(report)],
    )
    main()
    result = json.loads(capsys.readouterr().out)
    assert result == json.loads(report.read_text())
    assert result["input_frames"] == 25
    assert set(tmp_path.iterdir()) == {report}
