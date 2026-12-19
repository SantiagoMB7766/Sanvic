from dataclasses import replace

import pytest

from sanvic.detection import Detection
from tools.detector_soak import main, run_soak


class FakeDetector:
    def __init__(self, *, drift=False, fail=False, mutate=False):
        self.calls = 0
        self.drift = drift
        self.fail = fail
        self.mutate = mutate

    def detect(self, frame):
        self.calls += 1
        if self.fail and self.calls == 7:
            raise RuntimeError("injected forward failure")
        if self.mutate:
            frame.setflags(write=True)
            frame.fill(1)
        if not frame[0, 0, 0]:
            return ()
        result = Detection(11, "stop sign", .8, (1., 2., 3., 4.))
        if self.drift and self.calls > 6:
            result = replace(result, score=.7)
        return (result,)

    def metadata(self):
        return {"model_id": "fake"}


def memory():
    return {"status": "available", "peak_resident_bytes": 100}


def test_soak_accounting_and_ordered_output_hash():
    detector = FakeDetector()
    report = run_soak(detector, memory, blocks=3, cycles=2, retention=4)
    assert report["forwards"] == report["rate_limited"] == detector.calls == 18
    assert report["deterministic_outputs"] and report["memory_available"]
    assert report["physical_validated"] is report["semantic_accuracy_validated"] is False
    assert len(set(report["inputs_sha256"])) == 3
    assert report["input_payload_bytes"] == 3 * 640 * 640 * 3
    rows = report["blocks"]
    assert [row["retained"] for row in rows] == [4, 4, 4]
    assert [row["evicted"] for row in rows] == [2, 8, 14]
    assert [row["detections"] for row in rows] == [4, 4, 4]
    assert all(row["forwards"] == row["rate_limited"] == 6 for row in rows)
    assert len({row["output_sha256"] for row in rows}) == 1
    assert all(row["wall_ns"] >= 0 and row["cpu_ns"] >= 0 for row in rows)


def test_soak_reports_drift_and_missing_memory():
    report = run_soak(FakeDetector(drift=True), lambda: {"status": "unavailable"},
                      blocks=3, cycles=2)
    assert not report["deterministic_outputs"] and not report["memory_available"]
    assert [row["matches_first"] for row in report["blocks"]] == [True, False, False]


@pytest.mark.parametrize("kwargs", [
    {"blocks": 1}, {"blocks": True}, {"blocks": 1441}, {"cycles": 0},
    {"cycles": 121}, {"blocks": 1440, "cycles": 120}, {"retention": 65},
])
def test_soak_rejects_bad_budgets_before_forward(kwargs):
    detector = FakeDetector()
    with pytest.raises(ValueError, match="budget"):
        run_soak(detector, memory, **kwargs)
    assert detector.calls == 0


def test_soak_forward_failure_and_mutation_are_visible():
    with pytest.raises(RuntimeError, match="injected"):
        run_soak(FakeDetector(fail=True), memory)
    with pytest.raises(RuntimeError, match="changed"):
        run_soak(FakeDetector(mutate=True), memory)


def test_soak_cli_does_not_replace_or_publish_failed_load(tmp_path):
    report = tmp_path / "report.json"
    args = ["--detector", "yolox-s", "--model", str(tmp_path / "missing.onnx"),
            "--report", str(report)]
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2 and not report.exists()
    assert not list(tmp_path.iterdir())
    report.write_text("existing", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2 and report.read_text(encoding="utf-8") == "existing"
