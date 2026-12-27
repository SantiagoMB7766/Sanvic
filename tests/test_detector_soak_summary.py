"""Generated profiles, no model files or performance claims."""

from dataclasses import asdict
import pytest

from sanvic import detection, nanodet
from tools.detector_soak import run_soak
from tools.detector_soak_summary import compare_soaks


def profile(adapter, *, retention=2):
    class Empty:
        def detect(self, frame):
            return ()

        def metadata(self):
            return dict(
                model_id=adapter.MODEL_ID,
                model_size_bytes=adapter.MODEL_SIZE_BYTES,
                model_sha256=adapter.MODEL_SHA256,
                backend="opencv_cpu",
                settings=asdict(detection.DetectionSettings()),
            )

    def memory():
        return dict(
            status="available",
            method="fixture",
            peak_resident_bytes=200,
            current_resident_bytes=100,
        )

    report = run_soak(Empty(), memory, blocks=4, cycles=1, retention=retention)
    report.update(
        verified_local_adapter=True,
        revision=dict(sha="1" * 40, tracked_changes=False, untracked_files=False),
        environment=dict(
            os="fixture",
            architecture="fixture",
            python="fixture",
            numpy="fixture",
            opencv="fixture",
            opencl=False,
            opencv_threads=1,
        ),
        memory_before_load=memory(),
        memory_after_load=memory(),
    )
    for i, row in enumerate(report["blocks"]):
        row.update(
            wall_ns=3_000_000_000, cpu_ns=1_000_000_000, inference_wall_seconds=i * 0.3
        )
        row["memory"]["current_resident_bytes"] += i
    return report


def test_block_cost_includes_warmup_and_keeps_drift_and_missing_rss():
    a, b = profile(detection), profile(nanodet)
    b["blocks"][1]["memory"]["current_resident_bytes"] = None
    b["blocks"][2].update(output_sha256="b" * 64, matches_first=False)
    b["deterministic_outputs"] = False
    left, right = compare_soaks(a, b)
    assert left["mean_inference_ms"] == pytest.approx(150)
    assert left["p95_block_mean_ms"] == pytest.approx(300)
    assert left["cpu_s"] == 4 and left["forwards_per_s"] == 1
    assert left["rss_median_delta_bytes"] == 2
    assert left["detections"] == 0 and left["deterministic"]
    assert not right["deterministic"] and right["rss_samples"] == 3
    assert right["rss_median_delta_bytes"] is None and right["peak_bytes"] == 200


@pytest.mark.parametrize(
    "path,value",
    [
        (("inputs_sha256", 0), "f" * 64),
        (("model", "model_sha256"), "b" * 64),
        (("revision", "sha"), "f" * 40),
        (("revision", "tracked_changes"), True),
        (("environment", "opencv"), "different"),
        (("environment", "opencv_threads"), True),
        (("forwards",), 11),
        (("memory_available",), False),
        (("blocks", 0, "wall_ns"), 0),
        (("blocks", 2, "evicted"), 1),
        (("blocks", 2, "detections"), 1),
        (("blocks", 1, "inference_wall_seconds"), float("nan")),
        (("blocks", 0, "memory", "peak_resident_bytes"), True),
        (("blocks", 2, "output_sha256"), "c" * 64),
        (("blocks", 1, "block"), True),
    ],
)
def test_reject_incompatible_metadata_or_accounting(path, value):
    a, b = profile(detection), profile(nanodet)
    target = b
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValueError):
        compare_soaks(a, b)


def test_matching_workload_required_and_absent_peak_not_zero():
    a, b = profile(detection), profile(nanodet)
    with pytest.raises(ValueError):
        compare_soaks(a, profile(nanodet, retention=1))
    for row in b["blocks"]:
        row["memory"].update(
            status="unavailable", current_resident_bytes=None, peak_resident_bytes=None
        )
    b["memory_available"] = False
    right = compare_soaks(a, b)[1]
    assert right["peak_bytes"] is None and right["rss_samples"] == 0
    assert not right["memory_available"]
    del a["revision"]
    with pytest.raises(ValueError):
        compare_soaks(a, b)


def test_notebook_offline_and_generated_pair(tmp_path, capsys):
    import json
    from test_temporal_notebook import execute_notebook

    lab = execute_notebook("05_detector_soak.ipynb", 2)
    assert lab["paths"] == (None, None)
    a, b = profile(detection), profile(nanodet)
    report = tmp_path / "generated.json"
    report.write_text(json.dumps(a), encoding="utf-8")
    pair = lab["display_costs"](lab["read_report"](report), b)
    assert pair == compare_soaks(a, b)
    assert "p95 de las medias" in capsys.readouterr().out


@pytest.mark.parametrize("data", [
    b'{"a":{"x":1,"x":2}}', b'{"x":NaN}', b'{"x":Infinity}',
    b'{"x":-Infinity}', b'{"x":1e9999}', b'[]', b'null',
])
def test_shared_report_reader_rejects_ambiguous_values(tmp_path, data):
    from tools.detector_soak_review import read_report

    path = tmp_path / "report.json"
    path.write_bytes(data)
    with pytest.raises(ValueError):
        read_report(path)


def test_notebook_clears_previous_result_and_keeps_its_budget(tmp_path):
    import json
    from pathlib import Path
    from test_temporal_notebook import execute_notebook
    from tools.detector_soak_review import read_report

    name = "05_detector_soak.ipynb"
    lab = execute_notebook(name, 2)
    assert lab["summaries"] is None
    path = tmp_path / "report.json"
    path.write_bytes(b"{}" + b" " * 1024**2)
    with pytest.raises(ValueError, match="Oversized"):
        read_report(path)
    assert lab["read_report"](path) == {}
    path.write_bytes(b'{"x":1,"x":2}')
    notebook = Path(__file__).resolve().parents[1] / "notebooks" / name
    cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
    code = [c for c in cells if c["cell_type"] == "code"][-1]
    lab.update(summaries=("stale",), paths=(path, path))
    with pytest.raises(ValueError, match="Duplicate"):
        exec("".join(code["source"]), lab)
    assert lab["summaries"] is None


@pytest.mark.parametrize("field,value", [
    ("peak_resident_bytes", True), ("current_resident_bytes", -1),
    ("method", ""), ("status", "unknown"),
])
def test_invalid_preload_memory_rejected(field, value):
    a, b = profile(detection), profile(nanodet)
    a["memory_before_load"][field] = value
    if field == "status":
        a["memory_available"] = False
    with pytest.raises(ValueError):
        compare_soaks(a, b)
