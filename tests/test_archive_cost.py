import json
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from sanvic import detection, nanodet
from sanvic.detector_lifecycle import Authority, Candidate
from test_visual_crossing_execute import Frame, fixture, opener
from tools.archive_cost import distribution, instrument, resident, summarize
from tools.visual_delivery import run_local_archive


def test_exclusive_cost_does_not_double_count_the_network():
    log = [
        ("begin", "archive", 10, 0), ("begin", "tracking", 14, 1),
        ("begin", "forward", 15, 2), ("end", "forward", 25, 16),
        ("end", "tracking", 28, 17), ("end", "archive", 30, 18),
    ]
    report = summarize(log)
    assert report["tracking"]["own_wall_ns"]["sum"] == 4
    assert sum(s["own_cpu_ns"]["sum"] for s in report.values()) == 18
    assert sum(s["own_wall_ns"]["sum"] for s in report.values()) == 20
    for bad in (log[:-1], log + log, log[:3] + log[4:],
                log[:3] + [("end", "forward", 24, 1)] + log[4:]):
        with pytest.raises(ValueError):
            summarize(bad)
    assert distribution(range(1, 21))["p95"] == 19


def test_simultaneous_rss_uses_paired_samples_only():
    result = resident([(1, 2, 900, 0), (5, 6, 800, 200), (9, 12, 400, 500)])
    assert result == dict(n=3, host=900, reader=500, simultaneous=1000,
                          max_gap_ns=3, max_skew_ns=3)
    for bad in ([], [(1, 2, 200, 0)], [(1, 4, 10, 10), (3, 5, 10, 10)]):
        with pytest.raises(ValueError):
            resident(bad)


def test_failed_measurement_unwinds_probes():
    original = Authority._transaction
    with pytest.raises(PermissionError):
        with instrument() as trace:
            raise PermissionError
    assert Authority._transaction is original
    with pytest.raises(ValueError):
        summarize(trace.events)


@pytest.mark.parametrize("model,variable", [(detection, "SANVIC_TEST_MODEL"),
                                             (nanodet, "SANVIC_TEST_NANODET")])
def test_instrumented_archive_preserves_rows(tmp_path, monkeypatch, model, variable):
    path = os.getenv(variable)
    if not path:
        # Exercise the actual adapter, including its setInput and forward boundaries.
        if model is nanodet:
            pytest.skip("Explicit approved NanoDet export required")
        path = tmp_path / "fake"
        path.write_bytes(b"fixture")

        class Net:
            def setPreferableBackend(self, value):
                pass

            def setPreferableTarget(self, value):
                pass

            def setInput(self, blob):
                assert blob.shape == (1, 3, 640, 640)

            def forward(self):
                return np.zeros((1, 8400, 85), np.float32)

        monkeypatch.setattr(cv2.dnn, "readNetFromONNX", lambda _: Net())
        monkeypatch.setattr(detection, "_verified_model_bytes", lambda *args: b"fixture")
        monkeypatch.setattr("sanvic.detector_lifecycle._recheck_model", lambda *args: None)
    _, profile = fixture(tmp_path)
    candidate = Candidate(model.MODEL_ID)
    rows = []

    def run(i):
        owner = Authority(tmp_path / f"log{i}", tmp_path / f"anchor{i}", now=lambda: 1)
        grant = owner.grant(owner.provision(), candidate, expires_ns=100)
        assert run_local_archive(
            tmp_path, profile, owner, grant, candidate, Path(path),
            opener([Frame(0, j * 24) for j in range(3)], []),
            attempt=str(i) * 64, revision="a" * 40, decoder_version="fixture",
            permitted=lambda: True, witness_sink=lambda seal: None,
            stage_private=lambda raw: rows.append(json.loads(raw)))
        assert owner.inspect() == grant

    threads, opencl = cv2.getNumThreads(), cv2.ocl.useOpenCL()
    try:
        run(0)
        with instrument() as trace:
            run(1)
    finally:
        cv2.setNumThreads(threads)
        cv2.ocl.setUseOpenCL(opencl)
    for field in ("frames", "closure"):
        assert rows[0][field] == rows[1][field]
    stats = summarize(trace.events)
    assert stats["frame"]["wall_ns"]["n"] == 3
    assert stats["forward"]["wall_ns"]["n"] == rows[0]["closure"]["detector_calls"] == 1
    assert stats["publish"]["wall_ns"]["n"] == 1
