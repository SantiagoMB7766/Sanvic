from contextlib import closing
from dataclasses import replace
import json
import sqlite3

import pytest

from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import FixtureDetector, bottle
from sanvic.offline_visual_crossing_trial import VisualSample
from tools.visual_delivery import _support, capture, deliver, verify


class Model(FixtureDetector):
    def metadata(self):
        return dict(model_sha256="b" * 64, backend="opencv_cpu", settings={"score_threshold": 0.4})


def recorded(tmp_path, *, missing=False):
    _, profile = fixture(tmp_path)
    model = Model([()] if missing else [(bottle(i * 4),) for i in range(3)])
    events = []
    witnesses = []
    payload, report = capture(
        tmp_path, profile, model, opener([Frame(i * 4, i * 24) for i in range(3)], events),
        attempt="1" * 64, revision="a" * 40, decoder_version="fixture",
        witness_sink=witnesses.append)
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
