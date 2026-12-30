from contextlib import closing
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import sqlite3

import cv2
import pytest

from sanvic import detection, nanodet
from sanvic.detector_lifecycle import Authority, Candidate
from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import FixtureDetector, bottle
from sanvic.offline_visual_crossing_trial import VisualSample
from tools.o03_media import drawn_bottle as _drawn_bottle
from tools.visual_delivery import (
    _support, capture, capture_guarded, deliver, deliver_guarded, run_local_archive, verify,
)


class Model(FixtureDetector):
    def metadata(self):
        return dict(model_sha256="b" * 64, backend="opencv_cpu", settings={"score_threshold": 0.4})


def recorded(tmp_path, *, missing=False, **options):
    _, profile = fixture(tmp_path)
    model = Model([()] if missing else [(bottle(i * 4),) for i in range(3)])
    events = []
    witnesses = []
    payload, report = capture(
        tmp_path, profile, model, opener([Frame(i * 4, i * 24) for i in range(3)], events),
        attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
        witness_sink=witnesses.append, **options)
    assert events == ["verified", "opened", "closed"]
    assert model.calls == (1 if missing else 3)
    assert len(witnesses) == 1
    return payload, profile, witnesses[0], report


@pytest.mark.parametrize("missing", [False, True])
def test_native_rows_retry_and_reopen(tmp_path, missing):
    payload, profile, witness, report = recorded(tmp_path, missing=missing)
    path = tmp_path / "delivery.db"
    with closing(sqlite3.connect(path)) as db:
        assert deliver(db, payload, profile, witness, permitted=lambda: True)
    with closing(sqlite3.connect(path)) as db:
        assert not deliver(db, payload, profile, witness, permitted=lambda: True)
        ((raw,),) = db.execute("SELECT payload FROM visual_v1").fetchall()
        closure = verify(raw, profile, witness)
        assert closure["hybrid"] == report["hybrid"]
        assert closure["physical"] == "abstain"
        if missing:
            assert [r["detections"] for r in json.loads(raw)["frames"]] == [[], None, None]
            assert closure["hybrid"]["outcome"] == "abstain"
            assert not closure["hybrid_support"]
        else:
            assert closure["hybrid_support"] == [
                dict(segment=1, first=0, last=2, first_ns=0, last_ns=80_000_000,
                     closed_at=None, reason="eof")]


def test_real_support_requires_adjacent_linked_observations():
    rows = [(0, 1), (80, 1), (161, 1), (170, 1), (171, 2), (179, None),
            (180, 3), (190, 3), (200, None), (210, 4)]
    samples = [VisualSample(i, ms * 1_000_000, segment, (1., 3.) if segment else None)
               for i, (ms, segment) in enumerate(rows)]
    assert [(s["first"], s["last"], s["closed_at"], s["reason"]) for s in _support(samples)] == [
        (0, 1, 2, "gap"), (2, 3, 4, "new_segment"), (6, 7, 8, "lost")]


def test_no_witness_for_failed_decoder(tmp_path):
    _, profile = fixture(tmp_path)
    events, sinks = [], []
    with pytest.raises(ValueError):
        capture(tmp_path, profile, Model([()]), opener([Frame(0, 0)], events),
                attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
                witness_sink=sinks.append)
    assert not sinks and events[-1] == "closed"


def test_corrupt_delivery_and_native_type_substitutions(tmp_path):
    payload, profile, witness, _ = recorded(tmp_path)
    for path, replacement in (
        (("header", "model", "settings", "score_threshold"), .1),
        (("frames", 0, "pts"), False), (("frames", 0, "index"), 0.0),
        (("frames", 0, "pixels"), "e" * 64), (("frames", 0, "detections", 0, "score"), .8),
        (("frames", 0, "detections", 0, "box_xyxy", 0), 52.0),
        (("frames", 0, "baseline", "timestamp_ns"), 1),
        (("frames", 1, "hybrid", "segment"), None),
        (("closure", "physical"), "crossing"), (("closure", "eof"), 1),
        (("closure", "hybrid_support", 0, "reason"), "lost"),
        (("closure", "baseline", "covered_ns"), -1),
    ):
        data = json.loads(payload)
        cursor = data
        for field in path[:-1]:
            cursor = cursor[field]
        cursor[path[-1]] = replacement
        changed = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        assert changed != payload
        with pytest.raises(ValueError):
            verify(changed, profile, witness)
    for raw in (payload[:-1], payload + b" ", b'{"frames":[],' + payload[1:]):
        with pytest.raises(ValueError):
            verify(raw, profile, witness)
    with pytest.raises(ValueError):
        verify(payload, replace(profile, native_pts=(0, 25, 48)), witness)


def test_withdrawal_after_insert_and_conflicting_replay(tmp_path):
    payload, profile, witness, _ = recorded(tmp_path)
    with closing(sqlite3.connect(tmp_path / "local.db")) as db:
        db.execute("CREATE TABLE visual_v1(attempt TEXT PRIMARY KEY, payload BLOB)")
        decisions = iter((True, False))
        with pytest.raises(PermissionError):
            deliver(db, payload, profile, witness, permitted=lambda: next(decisions))
        assert not db.execute("SELECT * FROM visual_v1").fetchall()
        db.execute("INSERT INTO visual_v1 VALUES(?,?)", (witness.attempt, b"prior"))
        db.commit()
        with pytest.raises(ValueError, match="Conflicting"):
            deliver(db, payload, profile, witness, permitted=lambda: True)
        assert db.execute("SELECT payload FROM visual_v1").fetchall() == [(b"prior",)]


@pytest.fixture
def local_detector(monkeypatch):
    candidate = Candidate(detection.MODEL_ID)

    class Local(Model):
        def __init__(self, path, settings):
            super().__init__([(bottle(i * 4),) for i in range(3)])

        def metadata(self):
            return dict(model_id=candidate.model_id, model_sha256=candidate.model, backend="opencv_cpu",
                        settings=asdict(candidate.settings))

    monkeypatch.setattr(detection, "YoloXDetector", Local)
    monkeypatch.setattr("sanvic.detector_lifecycle._recheck_model", lambda *args: None)
    return candidate


@pytest.mark.parametrize("retire_first", [False, True])
def test_guarded_archive_commits_only_against_current_inferences(tmp_path, local_detector, retire_first):
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    candidate = local_detector
    grant = owner.grant(owner.provision(), candidate, expires_ns=100)
    seals = []
    raw, _ = capture_guarded(
        tmp_path, profile, owner, grant, candidate, tmp_path / "model",
        opener([Frame(i * 4, i * 24) for i in range(3)], []),
        attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
        witness_sink=seals.append, permitted=lambda: True)
    seal, = seals

    def publish():
        return deliver_guarded(owner, grant, candidate, raw, profile, seal, permitted=lambda: True)

    if not retire_first:
        assert publish()
        assert not publish()
    owner.stop(grant, "retired")
    with pytest.raises(PermissionError):
        publish()
    with closing(sqlite3.connect(owner.journal)) as db:
        assert db.execute("SELECT count(*) FROM receipts").fetchone() == (3 if retire_first else 4,)
        if not retire_first:
            assert db.execute("SELECT payload FROM local_delivery").fetchall() == [(raw,)]


@pytest.fixture
def isolated_cpu():
    threads, opencl = cv2.getNumThreads(), cv2.ocl.useOpenCL()
    try:
        yield
    finally:
        cv2.setNumThreads(threads)
        cv2.ocl.setUseOpenCL(opencl)


@pytest.mark.parametrize("real", [False, True], ids=["fixture", "onnx"])
def test_first_pending_archive_after_retirement(tmp_path, isolated_cpu, request, real):
    if real:
        path = os.getenv("SANVIC_TEST_MODEL")
        if not path:
            pytest.skip("Explicit approved YOLOX-S export required")
        candidate, model = Candidate(detection.MODEL_ID), Path(path)
    else:
        candidate, model = request.getfixturevalue("local_detector"), tmp_path / "model"
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=100)
    other = Authority(owner.journal, owner.witness, now=lambda: 1)
    events, seals, staged = [], [], []

    def stage(raw):
        assert events[-1] == "closed"
        assert verify(raw, profile, seals[-1])["detector_calls"] > 0
        staged.append(raw)
        if len(staged) == 2:
            other.stop(grant, "retired")

    def run(attempt):
        return run_local_archive(
            tmp_path, profile, owner, grant, candidate, model,
            opener([Frame(i * 4, i * 24) for i in range(3)], events),
            attempt=attempt, revision="a" * 40, decoder_version="fixture",
            permitted=lambda: True, witness_sink=seals.append, stage_private=stage)

    assert run("1" * 64) is True
    with pytest.raises(PermissionError, match="^Unavailable or obsolete detector$"):
        run("2" * 64)
    assert len(staged) == len(seals) == 2
    reopened = Authority(owner.journal, owner.witness, now=lambda: 1)
    barrier = reopened.inspect()
    assert barrier.reason == "retired" and barrier.retired == (candidate.model,)
    reopened.drained(barrier)
    with pytest.raises(PermissionError, match="^Unavailable or obsolete detector$"):
        deliver_guarded(reopened, grant, candidate, staged[1], profile, seals[1], permitted=lambda: True)
    with closing(sqlite3.connect(owner.journal)) as db:
        assert db.execute("SELECT attempt,payload FROM local_delivery").fetchall() == [
            ("delivery:" + "1" * 64, staged[0])]
        assert db.execute("SELECT attempt FROM receipts WHERE attempt LIKE 'delivery:%'").fetchall() == [
            ("delivery:" + "1" * 64,)]
        calls = sum(json.loads(data)["closure"]["detector_calls"] for data in staged)
        assert db.execute("SELECT count(*) FROM receipts").fetchone() == (calls + 1,)


def test_local_profile_rejected_before_decode(tmp_path, isolated_cpu, monkeypatch, local_detector):
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), local_detector, expires_ns=100)

    def run(candidate):
        run_local_archive(tmp_path, profile, owner, grant, candidate, tmp_path / "model",
                          pytest.fail, attempt="3" * 64, revision="a" * 40, decoder_version="fixture",
                          witness_sink=pytest.fail, permitted=lambda: True)

    with pytest.raises(PermissionError, match="Unsupported local detector settings"):
        run(replace(local_detector, max_forward_ns=1))
    with monkeypatch.context() as patch:
        patch.setattr(cv2.ocl, "useOpenCL", lambda: True)
        with pytest.raises(RuntimeError, match="CPU profile unavailable"):
            run(local_detector)
    assert owner.inspect() == grant


def test_guarded_archive_needs_space_for_delivery_before_loading(tmp_path, monkeypatch):
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    candidate = Candidate(detection.MODEL_ID)
    grant = owner.grant(owner.provision(), candidate, expires_ns=100)
    monkeypatch.setattr("sanvic.detector_lifecycle._LIMIT", len(profile.native_pts))
    monkeypatch.setattr(detection, "YoloXDetector", lambda *_: pytest.fail("loaded without headroom"))
    events = []
    with pytest.raises(PermissionError, match="capacity"):
        capture_guarded(
            tmp_path, profile, owner, grant, candidate, tmp_path / "model", opener([], events),
            attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
            witness_sink=pytest.fail, permitted=lambda: True)
    assert not events and owner.inspect() == grant


def test_withdraw_after_failed_seed_stops_even_without_forward(tmp_path, monkeypatch):
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    candidate = Candidate(detection.MODEL_ID)
    grant = owner.grant(owner.provision(), candidate, expires_ns=100)
    model = Model([()])
    monkeypatch.setattr(detection, "YoloXDetector", lambda *_: model)
    monkeypatch.setattr("sanvic.detector_lifecycle._recheck_model", lambda *args: None)
    events, seals, rows = [], [], []

    def withdraw(ref, *args):
        rows.append(ref.frame_index)
        owner.stop(grant, "retired")

    with pytest.raises(PermissionError):
        capture_guarded(
            tmp_path, profile, owner, grant, candidate, tmp_path / "model",
            opener([Frame(0, j * 24) for j in range(3)], events),
            attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
            witness_sink=seals.append, permitted=lambda: True, native_sink=withdraw)
    assert model.calls == 1 and rows == [0] and not seals and events[-1] == "closed"


def test_local_exports_bind_visual_calls_through_handoff(tmp_path):
    """Use only the generated decoder fixture, including its initial loss path."""
    models = [(detection.MODEL_ID, os.getenv("SANVIC_TEST_MODEL")),
              (nanodet.MODEL_ID, os.getenv("SANVIC_TEST_NANODET"))]
    if not all(path for _, path in models):
        pytest.skip("Explicit approved exports required")
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    state = owner.provision()
    expected = []
    for i, (name, path) in enumerate(models):
        candidate = Candidate(name)
        grant = owner.grant(state, candidate, expires_ns=100)
        seals = []
        raw, _ = capture_guarded(
            tmp_path, profile, owner, grant, candidate, Path(path),
            opener([Frame(0, j * 24) for j in range(3)], []),
            attempt=str(i) * 64, revision="a" * 40, decoder_version="fixture",
            permitted=lambda: True, witness_sink=seals.append)
        seal, = seals
        assert verify(raw, profile, seal)["detector_calls"] == 1
        assert deliver_guarded(owner, grant, candidate, raw, profile, seal, permitted=lambda: True)
        expected.append((raw,))
        state = owner.drained(owner.stop(grant, "retired"))
        with pytest.raises(PermissionError):
            deliver_guarded(owner, grant, candidate, raw, profile, seal, permitted=lambda: True)
    assert owner.inspect() == state
    with closing(sqlite3.connect(owner.journal)) as db:
        assert db.execute("SELECT payload FROM local_delivery ORDER BY rowid").fetchall() == expected


def test_guarded_yolox_tracks_drawn_label_until_removal(tmp_path):
    """Exercise the real detector, tracker and consumer with the generated decoder fixture."""
    path = os.getenv("SANVIC_TEST_MODEL")
    if not path:
        pytest.skip("Explicit approved YOLOX-S export required")
    _, profile = fixture(tmp_path, n=4)
    profile = replace(profile, seed_box=(96, 88, 134, 130))
    frames = []
    for i, offset in enumerate((0, 4, 8, None)):
        frame = Frame(0, i * 24)
        frame.pixels = cv2.rotate(_drawn_bottle(offset), cv2.ROTATE_90_COUNTERCLOCKWISE)
        frames.append(frame)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    candidate = Candidate(detection.MODEL_ID)
    grant = owner.grant(owner.provision(), candidate, expires_ns=100)
    events, seals = [], []
    raw, _ = capture_guarded(
        tmp_path, profile, owner, grant, candidate, Path(path), opener(frames, events),
        attempt="2" * 64, revision="a" * 40, decoder_version="fixture",
        witness_sink=seals.append, permitted=lambda: True)
    seal, = seals
    result = verify(raw, profile, seal)
    assert events == ["verified", "opened", "closed"]
    assert result["physical"] == "abstain" and result["detector_calls"] == 4
    span, = result["hybrid_support"]
    assert (span["first"], span["last"], span["closed_at"], span["reason"]) == (0, 2, 3, "lost")
    rows = json.loads(raw)["frames"]
    assert [sum(d["class_id"] == 39 for d in r["detections"]) for r in rows] == [1, 1, 1, 0]
    assert deliver_guarded(owner, grant, candidate, raw, profile, seal, permitted=lambda: True)
    idle = owner.drained(owner.stop(grant, "replaced"))
    new = owner.grant(idle, candidate, expires_ns=100)
    with pytest.raises(PermissionError):
        deliver_guarded(owner, new, candidate, raw, profile, seal, permitted=lambda: True)
    owner.drained(owner.stop(new, "retired"))
    with closing(sqlite3.connect(owner.journal)) as db:
        assert db.execute("SELECT payload FROM local_delivery").fetchall() == [(raw,)]
        assert db.execute("SELECT generation FROM receipts").fetchall() == [(1,)] * 5


@pytest.mark.parametrize("withdraw", [False, True])
def test_serial_grid_delivery_and_withdrawal(tmp_path, isolated_cpu, local_detector, withdraw):
    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), local_detector, expires_ns=100)
    ticks, events, seals = [], [], []

    def permitted():
        return not withdraw or len(ticks) < 2

    def run():
        return run_local_archive(
            tmp_path, profile, owner, grant, local_detector, tmp_path / "model",
            opener([Frame(i * 4, i * 24) for i in range(3)], events),
            attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
            permitted=permitted, witness_sink=seals.append, wait_grid=ticks.append)

    if withdraw:
        with pytest.raises(PermissionError, match="Grid release withdrawn"):
            run()
        assert ticks == [0, 1] and not seals
    else:
        assert run() is True
        assert ticks == [0, 1, 2] and len(seals) == 1
    assert events == ["verified", "opened", "closed"]
    with closing(sqlite3.connect(owner.journal)) as db:
        if withdraw:
            assert db.execute("SELECT count(*) FROM receipts").fetchone() == (1,)
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_delivery'").fetchall()
        else:
            ((payload,),) = db.execute("SELECT payload FROM local_delivery").fetchall()
            assert verify(payload, profile, seals[0])["detector_calls"] == 3


def test_recovery_pool_alone_keeps_serial_detector_timing(tmp_path, isolated_cpu):
    _, profile = fixture(tmp_path)
    detector = Model([()])
    seals = []
    raw, report = capture(
        tmp_path, profile, detector, opener([Frame(i * 4, i * 24) for i in range(3)], []),
        attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
        witness_sink=seals.append, parallel_recovery=True)
    assert "detector_wait" not in report["timing"]
    assert report["timing"]["detector"]["calls"] == 1
    assert verify(raw, profile, seals[0])["detector_calls"] == 1


@pytest.mark.parametrize("withdraw", [False, True])
def test_contact_reuses_committed_hybrid_tracks(tmp_path, local_detector, isolated_cpu, withdraw):
    from tools.visual_review import review_page
    from sanvic.temporal import SessionClock
    from tools.contact_review import contact_observer
    from tools.contact_transition_lab import Profile

    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), local_detector, expires_ns=100)
    retained, seals, events, seen, staged = [], [], [], [], []
    attempt = "1" * 64

    def provider(track):
        assert events == ["verified", "opened", "closed"]
        with closing(sqlite3.connect(owner.journal)) as db:
            assert db.execute("SELECT count(*) FROM receipts").fetchone() == (4,)
        seen.append(track.ref.frame_index)
        return None

    observer = contact_observer(
        profile, SessionClock("generated", profile.clip, "video_position", "reported", 1666667),
        Profile(1000, 10000, 3000, 150000000, 40000000, 2, 600000000),
        provider=provider, attempt=attempt, evaluate_allowed=lambda: not (withdraw and seen),
        reviewer="chosen", review_allowed=lambda: True, retain=retained.append)

    def run():
        return run_local_archive(
            tmp_path, profile, owner, grant, local_detector, tmp_path / "model",
            opener([Frame(i * 4, i * 24) for i in range(3)], events),
            attempt=attempt, revision="a" * 40, decoder_version="fixture",
            witness_sink=seals.append, permitted=lambda: True, committed_tracks=observer,
            stage_private=staged.append)

    if withdraw:
        with pytest.raises(PermissionError):
            run()
        assert seen == [0] and not retained
    else:
        assert run()
        binding, = retained
        assert seen == [0, 1, 2]
        assert binding.witness == seals[0]
        assert binding.report.unknown == 3 and not binding.report.candidates
        assert binding.report.runs[0].reason == "missing_witness"
        with closing(sqlite3.connect(":memory:")) as db:
            assert deliver(db, staged[0], profile, seals[0], permitted=lambda: True)
            page = review_page(db, profile, seals[0], permitted=lambda: True)
            assert all("contact_lab" not in row for row in page["frames"])
            binding.annotate(page)
            assert page["physical"] == "abstain"
            assert [r["contact_lab"]["reason"] for r in page["frames"]] == ["missing_witness"] * 3
    assert events == ["verified", "opened", "closed"]


def test_missing_seed_preserves_detector_omissions_in_contact_tracks(tmp_path):
    _, profile = fixture(tmp_path)
    model = Model([()])
    tracks = []
    _, report = capture(
        tmp_path, profile, model, opener([Frame(i * 4, i * 24) for i in range(3)], []),
        attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
        witness_sink=lambda _: None, track_sink=tracks.append)
    assert model.calls == 1
    assert [t.reason for t in tracks] == ["no_bottle", "unseeded", "unseeded"]
    assert [t.ref.timestamp_ns for t in tracks] == list(profile.expected_ns)
    assert report["physical_event_emitted"] is False

def test_optional_partial_diagnostics_do_not_change_visual_delivery_bytes(tmp_path):
    ordinary, profile, witness, _ = recorded(tmp_path)
    sparse = []
    experimental, actual, seal, _ = recorded(
        tmp_path, partial_sink=sparse.append, partial_permitted=lambda: True)
    assert actual.expected_ns == profile.expected_ns and actual.sha256 == profile.sha256
    assert experimental == ordinary and seal == witness
    assert not sparse


def test_partial_sink_requires_permission_before_capture(tmp_path):
    with pytest.raises(ValueError, match='Partial diagnostics'):
        recorded(tmp_path, partial_sink=lambda _: None)
    with pytest.raises(PermissionError, match='Partial diagnostics'):
        recorded(tmp_path, partial_sink=lambda _: None, partial_permitted=lambda: False)


@pytest.mark.parametrize("withdraw", [False, True])
def test_committed_partial_observer_after_verified_commit(tmp_path, local_detector, isolated_cpu, withdraw):
    from tools.partial_review import partial_observer

    _, profile = fixture(tmp_path)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), local_detector, expires_ns=100)
    retained, seals, events, staged = [], [], [], []
    attempt = "1" * 64
    live = [True]

    def retain(binding):
        assert events == ["verified", "opened", "closed"]
        with closing(sqlite3.connect(owner.journal)) as db:
            assert db.execute("SELECT count(*) FROM receipts").fetchone() == (4,)
        retained.append(binding)

    def stage(payload):
        staged.append(payload)
        if withdraw:
            live[0] = False

    observer = partial_observer(profile, attempt=attempt, reviewer="chosen",
                                review_allowed=lambda: True, retain=retain)

    def run():
        return run_local_archive(
            tmp_path, profile, owner, grant, local_detector, tmp_path / "model",
            opener([Frame(i * 4, i * 24) for i in range(3)], events),
            attempt=attempt, revision="a" * 40, decoder_version="fixture",
            witness_sink=seals.append, permitted=lambda: True,
            committed_partials=observer, partial_permitted=lambda: live[0],
            stage_private=stage)

    if withdraw:
        with pytest.raises(PermissionError):
            run()
        assert not retained
    else:
        assert run()
        binding, = retained
        assert binding.witness == seals[0] and not binding.regions
    assert events == ["verified", "opened", "closed"]
    assert len(staged) == 1
