from contextlib import closing
from dataclasses import replace
import hashlib
import json
import sqlite3
from threading import Event

import cv2
import pytest

from sanvic import coreml_detector as ml, detection
from sanvic.detector_lifecycle import Authority, Candidate
from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import bottle
from tools import archive_cost as cost, visual_crossing_lab as lab
from tools.visual_delivery import capture_guarded, frame_plan_digest


def test_release_clock_never_rebases_or_releases_early(monkeypatch):
    readings = iter([100, 101, 2_000, 41_666_765, 41_666_766, 110_000_000])
    sleeps = []
    monkeypatch.setattr(cost, "perf_counter_ns", lambda: next(readings))
    monkeypatch.setattr(cost, "sleep", sleeps.append)
    clock = cost.FrameClock(24)
    assert clock.wait(0) == 100
    with pytest.raises(ValueError):
        clock.wait(2)
    assert clock.wait(1) == 41_666_766
    assert clock.wait(2) == 83_333_433
    assert sleeps == [41_664_766 / 10**9, 1 / 10**9]
    with pytest.raises(ValueError):
        clock.wait(2)


def test_cadence_includes_cold_start_and_does_not_cancel_lateness():
    ticks = [0, 41_666_666, 83_333_333, 125_000_000]
    result = cost.cadence(ticks, [95_000_000, 96_000_000, 124_999_999, 166_666_667], hz=24)
    assert result["late"] == 3
    assert result["peak_outstanding"] == 3
    assert result["drift_ns"] == -53_333_333
    assert result["jitter_ns"]["max"] == 40_666_666
    assert cost.cadence([0, 50_000_000], [50_000_000, 100_000_000], hz=20)["late"] == 0
    for bad in ([1], [1, 2], [1, 50_000_000, 90_000_000, 89_000_000],
                [1, 50_000_000, 90_000_000, True]):
        with pytest.raises(ValueError):
            cost.cadence(ticks, bad, hz=24)
    with pytest.raises(ValueError):
        cost.cadence([0, 41_666_667], [1, 50_000_000], hz=24)


def test_delivery_schedule_requires_distinct_grant():
    c = Candidate(detection.MODEL_ID, coreml=ml.Program("a"*64, "fixture", ()), overlap=True)
    with pytest.raises(ValueError):
        replace(c, overlap_delivery=True)
    c = replace(c, frame_plan="c"*64)
    with pytest.raises(ValueError):
        replace(c, overlap=False, overlap_delivery=True)
    with pytest.raises(ValueError):
        replace(c, overlap_delivery=1)
    assert c.recipe != replace(c, overlap_delivery=True).recipe


@pytest.mark.parametrize("failure", [None, "publish", "hybrid", "withdraw", "gate"])
def test_only_private_tracking_can_pass_pending_commit(tmp_path, monkeypatch, failure):
    _, profile = fixture(tmp_path)
    frames = [Frame(0, i*24) for i in range(3)]
    pixels = tuple(hashlib.sha256(cv2.rotate(f.pixels, cv2.ROTATE_90_CLOCKWISE)).hexdigest()
                   for f in frames)
    args = dict(attempt="2"*64, revision="a"*40, decoder_version="fixture")
    candidate = Candidate(detection.MODEL_ID, coreml=ml.Program("a"*64, "fixture", ()),
                          frame_plan=frame_plan_digest(profile, pixels, **args),
                          overlap=True, overlap_delivery=True)
    owner = Authority(tmp_path / "log", tmp_path / "anchor", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=10)
    calls, published, observed, seals = [], [], [], []
    events, released = [], []
    revoked = Event()
    publishing, tracking = Event(), Event()
    publish, update = owner.publish, lab.BottleTracker.update

    def wait_grid(index):
        assert index == len(released) and events == ["verified", "opened"]
        if failure == "gate":
            revoked.set()
        released.append(index)

    def init(self, path, settings, program):
        self.settings, self._program, self.load_wall_seconds = settings, program, 0.

    def detect(self, frame):
        assert len(calls) < len(released) <= len(calls) + 2
        assert calls == published == observed
        calls.append(len(calls))
        return (bottle(0),)

    def concurrent(self, *a, **k):
        if k.get("support_box") is not None and not tracking.is_set():
            assert publishing.wait(5)
            tracking.set()
            if failure == "hybrid":
                raise ValueError(failure)
        return update(self, *a, **k)

    def delayed(*a, **k):
        index = json.loads(k["payload"])["index"]
        assert calls == [*published, index]
        publishing.set()
        assert tracking.wait(5)
        if failure == "publish":
            raise OSError("no space")
        if failure == "withdraw":
            owner.stop(grant, "retired")
        created = publish(*a, **k)
        published.append(index)
        return created

    def observe(ref, *_):
        observed.append(ref.frame_index)
        assert observed == published

    monkeypatch.setattr(ml.CoreMLDetector, "__init__", init)
    monkeypatch.setattr(ml.CoreMLDetector, "detect", detect)
    monkeypatch.setattr(ml.CoreMLDetector, "recheck", lambda *a: None)
    monkeypatch.setattr(lab.BottleTracker, "update", concurrent)
    monkeypatch.setattr(owner, "publish", delayed)

    def run():
        return capture_guarded(tmp_path, profile, owner, grant, candidate, tmp_path / "model",
                               opener(frames, events), **args, frame_pixels=pixels, wait_grid=wait_grid,
                               permitted=lambda: not revoked.is_set(), witness_sink=seals.append, native_sink=observe)

    threads = cv2.getNumThreads()
    cv2.setNumThreads(0)
    try:
        if failure == "gate":
            with pytest.raises(PermissionError, match="Grid release withdrawn"):
                run()
            assert released == [0] and not (calls or published or observed or seals)
        elif failure:
            with pytest.raises({"publish": OSError, "withdraw": PermissionError,
                                "hybrid": ValueError}[failure]):
                run()
            assert calls == [0] and not seals and not observed
            assert published == ([0] if failure == "hybrid" else [])
        else:
            run()
            assert released == observed == published == [0, 1, 2] and len(seals) == 1
    finally:
        cv2.setNumThreads(threads)
    assert events == ["verified", "opened", "closed"]
    assert tracking.is_set() == (failure != "gate")
    owner.inspect()
    with closing(sqlite3.connect(owner.journal)) as db:
        assert db.execute("SELECT COUNT(*) FROM receipts").fetchone() == (len(calls)+len(published),)
