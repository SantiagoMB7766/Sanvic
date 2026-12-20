import os
from pathlib import Path
import sqlite3

import pytest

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
    assert [row[0] for row in report["transitions"]] == list(range(13))
    assert [row[2] for row in report["transitions"] if row[1] == "draining"] == [
        "replaced", "retired", "degraded", "retired"]
    assert [row["generation"] for row in report["samples"]] == [1, 1, 4, 4, 10, 10]
    assert (report["unexpected"], report["committed"]) == (0, 6)
