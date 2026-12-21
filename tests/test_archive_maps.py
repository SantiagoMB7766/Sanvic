from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import sqlite3
from threading import Barrier, Event, current_thread

import cv2
import numpy as np
import pytest

from sanvic import coreml_detector as ml, detection
from sanvic.detector_lifecycle import Authority, Candidate
from sanvic.offline_bottle_tracking import BottleTracker, _peak
from test_offline_bottle_tracking import BOX, ref, scene
from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import bottle
from tools.archive_pipeline import _configure
from tools.visual_delivery import frame_plan_digest, run_local_archive


@pytest.fixture(autouse=True)
def isolated_threads():
    before, opencl = cv2.getNumThreads(), cv2.ocl.useOpenCL()
    cv2.setNumThreads(0)
    cv2.ocl.setUseOpenCL(False)
    try:
        yield
    finally:
        cv2.setNumThreads(before)
        cv2.ocl.setUseOpenCL(opencl)


def test_same_recovery_scores_segments_and_ambiguity_veto():
    seed = scene()
    blank = np.full_like(seed, 80)
    duplicate = seed.copy()
    duplicate[55:95, 155:205] = seed[55:95, 55:105]
    moved = cv2.warpAffine(seed, np.float32([[1, 0, 50], [0, 1, 5]]), (240, 180), borderValue=80)
    frames = [seed, blank, moved, moved, None, duplicate, seed]

    def replay(pool):
        tracker = BottleTracker("bottle", BOX, recovery_pool=pool)
        return [tracker.update(ref(i), frame) for i, frame in enumerate(frames)]

    expected = replay(None)
    assert expected[2].segment == 2 and expected[5].center is None
    with ThreadPoolExecutor(2, initializer=_configure) as pool:
        assert replay(pool) == expected


@pytest.mark.parametrize("fail", [0, 1, 2])
def test_failed_correlation_waits_for_every_reader(monkeypatch, fail):
    rendezvous, failed = Barrier(3, timeout=5), Event()
    completed = set()
    gray = scene()
    templates = tuple(gray[55:95, 55:105+i].copy() for i in range(3))

    def match(frame, template, method):
        assert frame is gray and method == cv2.TM_CCOEFF_NORMED
        assert not cv2.ocl.useOpenCL() and cv2.getNumThreads() == 1
        index = template.shape[1] - 50
        rendezvous.wait()
        if index == fail:
            failed.set()
            raise RuntimeError("correlation error")
        assert failed.wait(5)
        completed.add(index)

    monkeypatch.setattr(cv2, "matchTemplate", match)
    with ThreadPoolExecutor(2, initializer=_configure) as pool:
        with pytest.raises(RuntimeError, match="correlation error"):
            _peak(gray, templates, pool)
        assert completed == {0, 1, 2} - {fail}


@pytest.mark.parametrize("fail", [False, True])
def test_recovery_is_grant_bound_and_cannot_finalize_an_error(tmp_path, monkeypatch, fail):
    _, profile = fixture(tmp_path)
    frames = [Frame(0, i*24) for i in range(3)]
    frames[1].pixels.fill(80)
    pixels = tuple(sha256(cv2.rotate(f.pixels, cv2.ROTATE_90_CLOCKWISE)).hexdigest() for f in frames)
    args = dict(attempt="2"*64, revision="a"*40, decoder_version="fixture")
    base = Candidate(detection.MODEL_ID, coreml=ml.Program("a"*64, "fixture", ()),
                     frame_plan=frame_plan_digest(profile, pixels, **args), overlap=True)
    with pytest.raises(ValueError):
        replace(base, parallel_recovery=True)
    with pytest.raises(ValueError):
        replace(base, overlap_delivery=True, parallel_recovery=1)
    serial = replace(base, overlap_delivery=True)
    candidate = replace(serial, parallel_recovery=True)
    assert candidate.recipe != serial.recipe
    owner = Authority(tmp_path / "log", tmp_path / "anchor", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=10)
    seen, events, seals = set(), [], []
    match = cv2.matchTemplate

    def correlation(*a):
        worker = current_thread()
        if worker.name.startswith("archive-recovery"):
            seen.add(worker)
            if fail:
                raise RuntimeError("recovery failed")
        return match(*a)

    def init(self, path, settings, program):
        self.settings, self._program, self.load_wall_seconds = settings, program, 0.

    monkeypatch.setattr(cv2, "matchTemplate", correlation)
    monkeypatch.setattr(ml.CoreMLDetector, "__init__", init)
    monkeypatch.setattr(ml.CoreMLDetector, "detect", lambda *_: (bottle(),))
    monkeypatch.setattr(ml.CoreMLDetector, "recheck", lambda *_: None)

    def run(config):
        return run_local_archive(tmp_path, profile, owner, grant, config, tmp_path / "unused",
                                 opener(frames, events), **args, frame_pixels=pixels,
                                 permitted=lambda: True, witness_sink=seals.append)

    with pytest.raises(PermissionError):
        run(serial)
    assert not events
    if fail:
        with pytest.raises(RuntimeError, match="recovery failed"):
            run(candidate)
        assert not seals
    else:
        assert run(candidate) and len(seals) == 1
    assert events == ["verified", "opened", "closed"]
    assert 1 <= len(seen) <= 2 and not any(t.is_alive() for t in seen)
    assert owner.inspect() == grant
    with closing(sqlite3.connect(owner.journal)) as db:
        final = db.execute("SELECT COUNT(*) FROM local_delivery WHERE attempt=?",
                           ("delivery:" + args["attempt"],)).fetchone()
        assert final == (int(not fail),)
