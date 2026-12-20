import os
from pathlib import Path
import sqlite3

import pytest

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


def test_approved_exports_in_separate_process():
    first = os.environ.get("SANVIC_TEST_MODEL")
    update = os.environ.get("SANVIC_TEST_NANODET")
    if not first or not update:
        pytest.skip("Explicit local YOLOX-S and NanoDet exports required")
    report = exercise(Path(first), Path(update))
    assert [row[0] for row in report["transitions"]] == list(range(19))
    assert [row[2] for row in report["transitions"] if row[1] == "draining"] == [
        "degraded", "degraded", "replaced", "retired", "degraded", "retired"]
    assert [row["generation"] for row in report["samples"]] == [7, 7, 10, 10, 16, 16]
    assert (report["unexpected"], report["committed"], report["bundles"]) == (0, 9, 3)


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
