import importlib
import json
import os
import runpy
import sys
import time
from pathlib import Path

import numpy as np
import pytest


HERE = Path(__file__).resolve().parents[1] / "docs" / "experiments"
pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.getenv("SANVIC_CONCURRENCY_R3") != "1",
    reason="isolated hosted Linux lab only",
)


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(HERE))
    return importlib.import_module("concurrency_r3_runner")


def offer(scheduler, index, image, **options):
    now = time.monotonic_ns()
    return scheduler.offer(index, index * 40_000_000, now, image, **options)


@pytest.mark.parametrize("scene", ["stop", "rectangle"])
def test_static_scene_replay_matches_original_pixels_and_timestamps(lab, scene):
    source, _ = lab.regression_source(scene)
    _, template = next(source)
    original, _ = lab.regression_source(scene)
    expected_hash = lab.digest(template)
    for (timestamp, source_frame), (replay_time, replay_frame) in zip(
        original, lab.replay_template(template), strict=True,
    ):
        assert timestamp == replay_time
        assert lab.digest(source_frame) == lab.digest(replay_frame) == expected_hash


def test_saturation_and_borrowed_buffer(lab):
    oracle = runpy.run_path(str(HERE / "048-synthetic-acceptance.py"))["saturation"]()
    image = np.zeros((360, 640, 3), dtype=np.uint8)
    worker = lab.SupervisedWorker(image.shape, mode="gate")
    scheduler = lab.Scheduler(worker)
    try:
        original = lab.digest(image)
        first = offer(scheduler, 0, image)
        assert worker.wait_entered()
        middle = offer(scheduler, 1, image)
        image.fill(4)
        expected = lab.digest(image)
        last = offer(scheduler, 2, image)
        omitted = offer(scheduler, 3, image, abstain=True)
        image.fill(255)
        worker.release()
        assert scheduler.collect(5)
        assert worker.wait_entered()
        worker.release()
        assert scheduler.collect(5)
        assert (first.cause, middle.cause, last.cause, omitted.cause) == (
            "empty", "replaced", "empty", "abstain",
        )
        assert list(oracle.rows.values()).count("replaced") == 1
        assert first.result["frame_hash"] == original
        assert last.result["frame_hash"] == expected
        assert scheduler.visible is None and scheduler.copies == 3
    finally:
        closed = worker.close()
    assert lab.valid_close(closed, 0)


def test_reset_late_callback_and_fresh_worker(lab):
    oracle = runpy.run_path(str(HERE / "048-synthetic-acceptance.py"))["reset"]()
    image = np.zeros((640, 640, 3), dtype=np.uint8)
    old = lab.SupervisedWorker(image.shape, mode="gate")
    scheduler = lab.Scheduler(old)
    try:
        active = offer(scheduler, 0, image)
        assert old.wait_entered()
        pending = offer(scheduler, 1, image)
        scheduler.invalidate("fresh")
        with pytest.raises(RuntimeError, match="not collected"):
            scheduler.reset(old, "fresh")
        old.release()
        assert scheduler.collect(5)
        assert active.cause == pending.cause == "invalidated"
        assert scheduler.visible is None and scheduler.late_count == len(oracle.late) == 1
        assert active.published is None
    finally:
        closed = old.close()
    assert lab.valid_close(closed, 0)
    new = lab.SupervisedWorker(image.shape)
    try:
        scheduler.reset(new, "fresh")
        fresh = offer(scheduler, 0, image)
        assert scheduler.collect(5)
        assert fresh.session == "fresh" and fresh.cause == "empty"
        assert len({(row.session, row.index) for row in scheduler.rows}) == 3
    finally:
        closed = new.close()
    assert lab.valid_close(closed, 0)


def test_worker_failure_is_not_empty(lab):
    image = np.zeros((360, 640, 3), dtype=np.uint8)
    worker = lab.SupervisedWorker(image.shape, mode="error")
    scheduler = lab.Scheduler(worker)
    try:
        row = offer(scheduler, 0, image)
        assert worker.wait_entered()
        worker.release()
        assert scheduler.collect(5)
        assert row.cause == "failed" and row.published is None and scheduler.visible is None
    finally:
        closed = worker.close()
    assert lab.valid_close(closed, 0)


@pytest.mark.parametrize(("mode", "exitcode"), [("normal", 0), ("terminate", -15), ("kill", -9)])
def test_actual_worker_collection(lab, mode, exitcode, tmp_path):
    oracle = runpy.run_path(str(HERE / "048-synthetic-acceptance.py"))["blocked_close"](collected=True)
    assert oracle.close_reason is not None
    image = np.empty((360, 640, 3), dtype=np.uint8)
    samples = []
    for _ in range(10):
        worker = lab.SupervisedWorker(image.shape, mode=mode)
        scheduler = lab.Scheduler(worker)
        try:
            if mode != "normal":
                active = offer(scheduler, 0, image)
                assert worker.wait_entered()
                pending = offer(scheduler, 1, image)
                scheduler.invalidate()
                after = offer(scheduler, 2, image)
                assert all(row.cause == "censored" and row.published is None
                           for row in (active, pending, after))
        finally:
            closed = worker.close()
        samples.append(closed)
    artifact_dir = Path(os.environ["SANVIC_R3_REPORTS"]) if "SANVIC_R3_REPORTS" in os.environ else tmp_path
    (artifact_dir / f"close-{mode}.json").write_text(json.dumps(samples))
    assert all(lab.valid_close(result, exitcode) for result in samples)
    assert lab.quantile([result["elapsed_ns"] for result in samples], 99) <= 1_600_000_000


def test_unconditional_quantiles_preserve_omissions(lab):
    rows = [{"offered": 0, "published": 1}] * 98 + [{"offered": 0, "published": None}] * 2
    output = lab.measure(rows)
    assert output["F"][95]["age_ns"] == 1
    assert output["F"][99] == {"age_ns": None, "status": "not_reached", "F": 0.98}
    assert output["age"]["max"] == 1


def test_export_normalizes_pixel_boxes_on_rectangular_source(lab, tmp_path):
    rows = [{"index": 0, "published": 1,
             "result": {"objects": [[11, [64, 36, 320, 180], 0.75, True]]}}]
    lab.evaluate("rectangle", rows, tmp_path, boxes=[])
    _, frame, _ = (tmp_path / "predictions.jsonl").read_text().splitlines()
    assert json.loads(frame)["objects"] == [{"class_id": 11, "box": [0.1, 0.1, 0.5, 0.5],
                                             "score": 0.75}]
