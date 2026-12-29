"""Isolated projection tests. A double stands in for repository verify().

These do NOT verify the repository's producer or an actual media delivery.
"""

from dataclasses import dataclass
import hashlib
import json
import sqlite3
import sys
import types

import pytest
from tools.visual_review import review_page


@dataclass(frozen=True)
class Witness:
    attempt: str
    payload_sha: str


def fixture():
    attempt = "a" * 64
    rows = []
    for i, detections in enumerate(
        (
            [],
            None,
            [
                {
                    "class_id": 0,
                    "label": "person",
                    "box_xyxy": [0, 0, 5, 5],
                    "score": 0.8,
                }
            ],
            [
                {
                    "class_id": 39,
                    "label": "bottle",
                    "box_xyxy": [3, 5, 10, 15],
                    "score": 0.91,
                }
            ],
        )
    ):
        ns = 9007199254740993 + i * 40_000_000
        arm = {
            "index": i,
            "timestamp_ns": ns,
            "segment": 1 if i >= 2 else None,
            "coordinate_mm": [10.0, 20.0] if i >= 2 else None,
        }
        rows.append(
            dict(
                index=i,
                pts=5404319553 + 24 * i,
                ns=ns,
                detections=detections,
                pixels="secret-pixels",
                baseline=arm,
                hybrid=arm,
            )
        )
    arm = dict(
        outcome="abstain",
        reason="discontinuous_clip",
        samples=4,
        observed=2,
        ambiguous=0,
        covered_ns=40_000_000,
        span_ns=120_000_000,
        bracket=None,
    )
    closure = dict(
        eof=True,
        physical="abstain",
        physical_reason="missing_external_evidence",
        detector_calls=3,
        baseline=arm,
        hybrid=arm,
        hybrid_support=[
            dict(
                segment=1,
                first=2,
                last=3,
                first_ns=rows[2]["ns"],
                last_ns=rows[3]["ns"],
                closed_at=None,
                reason="eof",
            )
        ],
    )
    raw = json.dumps(
        dict(
            header=dict(grid=[600, 800], media="secret-media", attempt=attempt),
            frames=rows,
            closure=closure,
        ),
        sort_keys=True,
    ).encode()
    return raw, Witness(attempt, hashlib.sha256(raw).hexdigest())


@pytest.fixture
def archive(monkeypatch):
    raw, witness = fixture()
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE visual_v1(attempt TEXT PRIMARY KEY, payload BLOB)")
    db.execute("INSERT INTO visual_v1 VALUES (?, ?)", (witness.attempt, raw))
    db.commit()
    module = types.ModuleType("tools.visual_delivery")
    module.Witness = Witness
    calls = []

    def verify(payload, profile, pin):
        calls.append(payload)
        if hashlib.sha256(payload).hexdigest() != pin.payload_sha:
            raise ValueError("Invalid witness")
        return json.loads(payload)["closure"]

    module.verify = verify
    monkeypatch.setitem(sys.modules, "tools.visual_delivery", module)
    yield db, witness, calls
    db.close()


def page(archive, **kw):
    db, witness, _ = archive
    return review_page(db, None, witness, permitted=lambda: True, **kw)


def test_exact_clock_and_status(archive):
    result = page(archive)
    assert [r["detector_status"] for r in result["frames"]] == [
        "empty",
        "omitted",
        "no_bottle_proposed",
        "bottle_proposed",
    ]
    assert result["frames"][0]["ns"] == "9007199254740993"
    assert result["frames"][3]["bottle_proposals"] == [
        {"box_xyxy": [3, 5, 10, 15], "score": 0.91}
    ]
    assert result["physical"] == "abstain"
    serialized = json.dumps(result)
    assert all(
        x not in serialized
        for x in ("secret-media", "secret-pixels", "person", "a" * 64)
    )
    assert result["grid"] == {"width": 600, "height": 800}


def test_pages_are_contiguous_and_preserve_global_span(archive):
    a = page(archive, start=0, count=3)
    b = page(archive, start=a["next_start"], count=3)
    assert [r["index"] for r in a["frames"] + b["frames"]] == [0, 1, 2, 3]
    assert a["hybrid_support"] == b["hybrid_support"]
    assert b["hybrid_support"][0]["closed_at"] is None
    assert b["next_start"] is None
    assert len(archive[2]) == 2  # complete witness validation on each page


@pytest.mark.parametrize(
    "start,count", [(False, 1), (0, True), (-1, 1), (0, 0), (0, 257), (4096, 1), (4, 1)]
)
def test_bad_pages(archive, start, count):
    with pytest.raises(ValueError):
        page(archive, start=start, count=count)


@pytest.mark.parametrize("deny_at", [1, 2, 3, 4])
def test_withdrawal_at_every_gate(archive, deny_at):
    db, witness, calls = archive
    n = 0

    def permitted():
        nonlocal n
        n += 1
        return n < deny_at

    with pytest.raises(PermissionError):
        review_page(db, None, witness, permitted=permitted)
    assert n == deny_at
    if deny_at < 3:
        assert not calls


def test_truthy_permission_is_not_authority(archive):
    db, witness, _ = archive
    with pytest.raises(PermissionError):
        review_page(db, None, witness, permitted=lambda: 1)


def test_bad_witness_fails_before_projection(archive):
    db, witness, calls = archive
    bad = Witness(witness.attempt, "b" * 64)
    with pytest.raises(ValueError, match="Invalid witness"):
        review_page(db, None, bad, permitted=lambda: True)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "payload", [None, "not a blob", b"", b"x" * (16 * 1024 * 1024 + 1)]
)
def test_invalid_blob_not_passed_to_verifier(archive, payload):
    db, witness, calls = archive
    db.execute("UPDATE visual_v1 SET payload=?", (payload,))
    db.commit()
    with pytest.raises(ValueError, match="Missing or invalid"):
        page(archive)
    assert not calls


def test_missing_attempt(archive):
    db, witness, calls = archive
    db.execute("DELETE FROM visual_v1")
    db.commit()
    with pytest.raises(ValueError, match="Missing or invalid"):
        page(archive)
    assert not calls


def test_no_write_and_read_only_connection(tmp_path, archive):
    db, witness, _ = archive
    path = tmp_path / "sealed.db"
    with sqlite3.connect(path) as output:
        db.backup(output)
    before = path.read_bytes()
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as readonly:
        assert (
            review_page(readonly, None, witness, permitted=lambda: True)["total_frames"]
            == 4
        )
    assert path.read_bytes() == before


def test_open_transaction_rejected(archive):
    db, witness, _ = archive
    db.execute("BEGIN")
    try:
        with pytest.raises(ValueError, match="dedicated"):
            page(archive)
    finally:
        db.rollback()
