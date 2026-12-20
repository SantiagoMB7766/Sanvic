import os
from pathlib import Path
import sqlite3

import pytest

from sanvic import detection
from sanvic.detector_lifecycle import Authority, Candidate
from tools import r02_matrix
from tools.r02_matrix import _check_receipts, exercise


def test_oracle_rejects_reordering_and_unexpected_publications(tmp_path):
    p = tmp_path / "log"
    expected = [("one", 1, "original"), ("two", 4, "update")]
    db = sqlite3.connect(p)
    try:
        db.execute("CREATE TABLE receipts(attempt, generation, result)")
        db.executemany("INSERT INTO receipts VALUES(?,?,?)", expected)
        db.commit()
        _check_receipts(p, expected)
        with pytest.raises(RuntimeError, match="sequence"):
            _check_receipts(p, expected[::-1])
        db.execute("INSERT INTO receipts VALUES('late', 1, 'original')")
        db.commit()
        with pytest.raises(RuntimeError, match="sequence"):
            _check_receipts(p, expected)
    finally:
        db.close()


@pytest.mark.parametrize("reason,ack", [("replaced", True), ("retired", True), ("retired", False)])
def test_worker_requires_actual_resume_before_reporting_denial(tmp_path, monkeypatch, reason, ack):
    owner = Authority(tmp_path / "journal", tmp_path / "witness")
    grant = owner.grant(owner.provision(), Candidate(detection.MODEL_ID), expires_ns=2**63-1)
    calls = []

    class Model:
        def detect(self, frame):
            calls.append(frame.shape)
            return ()

    class Link:
        closed = False

        def send(self, message):
            if message == "denied_and_closed":
                assert ack
                return
            assert message[0] == "forward_complete"
            assert len(calls) == 1
            owner.stop(grant, reason)

        def poll(self, timeout):
            return ack

        def recv(self):
            return "continue"

        def close(self):
            self.closed = True

    monkeypatch.setattr(r02_matrix, "_cpu", lambda: None)
    monkeypatch.setattr(detection, "YoloXDetector", lambda *_: Model())
    monkeypatch.setattr("sanvic.detector_lifecycle._recheck_model", lambda *_: None)
    link = Link()
    args = (link, owner.journal, owner.witness, grant, tmp_path / "model")
    if ack:
        r02_matrix._pending(*args)
        assert link.closed
    else:
        with pytest.raises(RuntimeError, match="barrier acknowledgement"):
            r02_matrix._pending(*args)
    assert owner.inspect().reason == reason
    assert len(calls) == 1
    _check_receipts(owner.journal, [])


def test_approved_exports_in_separate_process():
    first = os.environ.get("SANVIC_TEST_MODEL")
    update = os.environ.get("SANVIC_TEST_NANODET")
    if not first or not update:
        pytest.skip("Explicit local YOLOX-S and NanoDet exports required")
    report = exercise(Path(first), Path(update))
    assert report["matrix"] == "offline-opencv-cpu/v3"
    assert [row[0] for row in report["transitions"]] == list(range(19))
    assert [row[2] for row in report["transitions"] if row[1] == "draining"] == [
        "degraded", "degraded", "replaced", "retired", "degraded", "retired"]
    assert [row["generation"] for row in report["samples"]] == [7, 7, 10, 10, 16, 16]
    assert (report["unexpected"], report["committed"], report["bundles"]) == (0, 9, 3)
    assert [(w["generation"], w["reason"]) for w in report["workers"]] == [
        (7, "replaced"), (16, "retired")]
    for row in report["samples"] + report["workers"]:
        memory = row["memory"]
        if memory["status"] == "available":
            assert memory["peak_resident_bytes"] > 0
        else:
            assert memory["peak_resident_bytes"] is None


def test_report_never_overwrites_or_certifies_a_changed_checkout(tmp_path, monkeypatch):
    dest = tmp_path / "report.json"
    args = ["--report", str(dest)]
    clean = dict(sha="a" * 40, tracked_changes=False, untracked_files=False)
    monkeypatch.setattr(r02_matrix, "checkout_revision", lambda: clean)
    monkeypatch.setattr(r02_matrix, "exercise", lambda *_: {"committed": 9})
    r02_matrix.main(args)
    original = dest.read_bytes()
    monkeypatch.setattr(r02_matrix, "exercise", lambda *_: pytest.fail("unexpected new run"))
    with pytest.raises(SystemExit):
        r02_matrix.main(args)
    assert dest.read_bytes() == original
    versions = iter((clean, dict(clean, sha="b" * 40)))
    monkeypatch.setattr(r02_matrix, "checkout_revision", lambda: next(versions))
    monkeypatch.setattr(r02_matrix, "exercise", lambda *_: {"committed": 9})
    other = tmp_path / "other.json"
    with pytest.raises(RuntimeError, match="checkout changed"):
        r02_matrix.main(["--report", str(other)])
    assert not other.exists()
