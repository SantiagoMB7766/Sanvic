"""Read-only projection of a verified historical or mobile delivery.

Candidate for a local reviewer, not an endpoint or a new evidence contract.
The host authenticates the reviewer and provides an independent ArchiveProfile
and Witness from custody, plus a live permission check bound to this attempt.
No media, inference, physical verdict, write, or access to other attempts.
"""

from collections.abc import Callable
import json
import re
import sqlite3
from typing import Any

_MAX_BYTES = 16 * 1024 * 1024
_MAX_PAGE = 256
_MAX_FRAMES = 4096
_ATTEMPT = re.compile(r"[0-9a-f]{64}")


def _gate(permitted: Callable[[], bool]) -> None:
    if permitted() is not True:
        raise PermissionError("Visual review unavailable")


def _load(db: sqlite3.Connection, attempt: str) -> bytes:
    # One SQL statement: distinguish absent and invalid BLOB without retrieving
    # an arbitrarily large value. A dedicated trusted connection is required.
    cursor = db.execute(
        "SELECT CASE WHEN typeof(payload)='blob' AND length(payload) BETWEEN 1 AND ? "
        "THEN payload ELSE NULL END FROM visual_v1 WHERE attempt=?",
        (_MAX_BYTES, attempt),
    )
    try:
        rows = cursor.fetchmany(2)
    finally:
        cursor.close()
    if len(rows) != 1 or type(rows[0][0]) is not bytes:
        raise ValueError("Missing or invalid visual delivery")
    return rows[0][0]


def _sample(row: dict) -> dict:
    found = row["detections"]
    proposals = (
        []
        if found is None
        else [
            {"box_xyxy": d["box_xyxy"], "score": d["score"]}
            for d in found
            if d["class_id"] == 39
        ]
    )
    status = (
        "omitted"
        if found is None
        else "empty"
        if not found
        else "bottle_proposed"
        if proposals
        else "no_bottle_proposed"
    )
    # Exact clock for JS clients (no float conversion). Only Bottle proposals
    # are exposed, not labels/boxes for other classes or source identifiers.
    return {
        "index": row["index"],
        "pts": str(row["pts"]),
        "ns": str(row["ns"]),
        "detector_status": status,
        "bottle_proposals": proposals,
        **{
            arm: {
                "segment": row[arm]["segment"],
                "nominal_interval_mm": row[arm]["coordinate_mm"],
            }
            for arm in ("baseline", "hybrid")
        },
    }


def _decision(row: dict) -> dict:
    # Explicit projection: no raw profile, source name, hashes, or path.
    return {
        "outcome": row["outcome"],
        "reason": row["reason"],
        "samples": row["samples"],
        "observed": row["observed"],
        "ambiguous": row["ambiguous"],
        "covered_ns": str(row["covered_ns"]),
        "span_ns": str(row["span_ns"]),
    }


def review_page(
    db: sqlite3.Connection,
    profile: Any,
    witness: Any,
    *,
    permitted: Callable[[], bool],
    start: int = 0,
    count: int = 64,
) -> dict:
    """Return one bounded page of observations and its whole-clip context.

    Call only on a dedicated local connection to a trusted archive, with a
    live permission for the *review* operation, separately from delivery.
    The host must coordinate revocation and release of the returned value;
    this function cannot retract a page already given to its caller.
    Every page rechecks the complete delivery against the external witness.
    No caller-controlled verification callback exists in the public API.
    """
    if (
        type(start) is not int
        or not 0 <= start < _MAX_FRAMES
        or type(count) is not int
        or not 1 <= count <= _MAX_PAGE
    ):
        raise ValueError("Invalid visual review page")
    if db.in_transaction:
        raise ValueError("Use a dedicated connection without an open transaction")
    _gate(permitted)
    from tools.visual_delivery import Witness

    if (
        type(witness) is not Witness
        or type(witness.attempt) is not str
        or not _ATTEMPT.fullmatch(witness.attempt)
    ):
        raise ValueError("Expected an independent visual witness")
    payload = _load(db, witness.attempt)
    _gate(permitted)
    return _project(payload, profile, witness, start, count, permitted)


def _project(payload, profile, witness, start, count, permitted, *, grant=None):
    """Common verified projection for the private archive and anchored journal."""
    from tools.visual_delivery import verify

    closure = verify(payload, profile, witness)
    _gate(permitted)
    # verify() has already checked canonical serialization, all fields,
    # independent witness, native clock, samples, and reconstructed closure.
    data = json.loads(payload)
    if (
        closure["physical"] != "abstain"
        or closure["eof"] is not True
        or closure["physical_reason"] != "missing_external_evidence"
    ):
        raise ValueError("Unsupported visual closure")
    if grant is not None:
        model = data["header"]["model"]
        if (type(model.get("generation")) is not int or model["generation"] != grant.generation
                or model.get("domain") != grant.domain or model.get("recipe") != grant.recipe
                or model.get("model_sha256") != grant.model):
            raise PermissionError("Visual model differs from grant")
    frames = data["frames"]
    if start >= len(frames):
        raise ValueError("Page starts outside verified delivery")
    stop = min(start + count, len(frames))
    result = {
        "kind": "visual-review-page/candidate-r1",
        "grid": {
            "width": data["header"]["grid"][0],
            "height": data["header"]["grid"][1],
        },
        "ticks_per_second": data["header"].get("ticks_per_second", 600),
        "total_frames": len(frames),
        "start": start,
        "stop": stop,
        "next_start": stop if stop < len(frames) else None,
        "physical": "abstain",
        "physical_reason": "missing_external_evidence",
        "detector_calls": closure["detector_calls"],
        "decisions": {arm: _decision(closure[arm]) for arm in ("baseline", "hybrid")},
        # Whole-clip spans preserve their original index and confirmation,
        # even when the current page intersects only part of a span.
        "hybrid_support": [
            {
                "segment": span["segment"],
                "first": span["first"],
                "last": span["last"],
                "first_ns": str(span["first_ns"]),
                "last_ns": str(span["last_ns"]),
                "closed_at": span["closed_at"],
                "reason": span["reason"],
            }
            for span in closure["hybrid_support"]
            if span["first"] < stop and span["last"] >= start
        ],
        "frames": [_sample(row) for row in frames[start:stop]],
    }
    _gate(permitted)
    return result
