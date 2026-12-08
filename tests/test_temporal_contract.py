"""Contract checks that tie the temporal profile to the existing synthetic path."""

import json
from pathlib import Path

import pytest

from sanvic import temporal
from sanvic.alerts import MAX_NS, AlertError, decode_event
from sanvic.backend.auth import PERMISSIONS
from sanvic.synthetic_alerts import synthetic_events


_VECTOR = (
    Path(__file__).resolve().parents[1]
    / "docs/decisions/examples/synthetic-adapter-v1.json"
)


def _event(**overrides):
    fixture = json.loads(_VECTOR.read_bytes())["fixture"]
    return json.loads(
        next(
            synthetic_events(
                1,
                source_id=fixture["source_id"],
                session_id=fixture["session_id"],
                scenario_id=fixture["scenario_id"],
                step_ns=1_000_000_000,
            )
        )
    ) | overrides


def test_temporal_and_event_profiles_share_the_same_uint63_limit():
    payload = next(
        synthetic_events(
            1,
            source_id="synthetic-source",
            session_id="synthetic-session",
            step_ns=MAX_NS,
        )
    )
    event = decode_event(payload)
    assert event.start_ns == 0
    assert event.end_ns == MAX_NS
    assert temporal.MAX_NS == MAX_NS
    assert temporal.from_decimal_string(temporal.to_decimal_string(event.end_ns)) == MAX_NS

    over = _event(end_ns=2**63)
    with pytest.raises(AlertError, match="^invalid_message$"):
        decode_event(json.dumps(over).encode())


def test_only_an_explicit_event_status_may_cross_the_adapter_boundary():
    fixture = json.loads(_VECTOR.read_bytes())["fixture"]
    statuses = [record["status"] for record in fixture["records"]]
    assert statuses == ["event", "observation", "skipped", "gap", "error", "abstain"]
    assert [temporal.emits_event(status) for status in statuses] == [True, False, False, False, False, False]


def test_invalid_event_version_is_rejected_before_queue_admission():
    payload = next(
        synthetic_events(
            1,
            source_id="synthetic-source",
            session_id="synthetic-session",
        )
    )
    data = json.loads(payload)
    data["schema_version"] = 2
    with pytest.raises(AlertError, match="^invalid_message$"):
        decode_event(json.dumps(data).encode())


def test_role_matrix_keeps_ingest_separate_from_read_review_audit_and_erase():
    assert PERMISSIONS == {
        "ingest": frozenset({"ingest"}),
        "reader": frozenset({"read"}),
        "reviewer": frozenset({"read", "review"}),
        "admin": frozenset({"audit"}),
        "eraser": frozenset({"erase"}),
    }
    assert "read" not in PERMISSIONS["ingest"]
    assert "review" not in PERMISSIONS["reader"]
    assert "audit" not in PERMISSIONS["reviewer"]


def test_review_queue_is_idempotent_and_rejects_changed_content():
    from sanvic.alerts import ReviewQueue

    payload = next(
        synthetic_events(
            1,
            source_id="synthetic-source",
            session_id="synthetic-session",
        )
    )
    queue = ReviewQueue()
    first = queue.submit(payload)
    assert queue.submit(payload) is first
    assert len(queue.pending()) == 1

    changed = json.loads(payload)
    changed["end_ns"] += 1
    with pytest.raises(AlertError, match="^id_conflict$"):
        queue.submit(json.dumps(changed).encode())
    assert len(queue.pending()) == 1
