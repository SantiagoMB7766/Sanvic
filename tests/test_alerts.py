from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import subprocess
import sys
from threading import Barrier

import pytest

from sanvic.alerts import AlertError, MAX_EVENT_BYTES, MAX_NS, ReviewQueue, decode_event
from sanvic.synthetic_alerts import synthetic_events


@pytest.fixture
def message():
    return json.loads(next(synthetic_events(1)))


def encode(message):
    return json.dumps(message).encode("utf-8")


def assert_error(code, operation, *args):
    with pytest.raises(AlertError) as error:
        operation(*args)
    assert error.value.code == code
    assert str(error.value) == code
    return error.value


def test_v1_accepts_boundaries_and_optional_metadata(message):
    message.update(event_id="A" * 64, start_ns=MAX_NS - 1, end_ns=MAX_NS)
    payload = encode(message)
    event = decode_event(payload.ljust(MAX_EVENT_BYTES))
    assert (event.schema_version, event.kind, event.event_type) == (1, "observable_event", "generic_test")
    assert event.event_id == "A" * 64
    assert (event.start_ns, event.end_ns) == (MAX_NS - 1, MAX_NS)
    assert event.uncertainty == "none_known"
    assert event.metadata.scenario_id == "generic"
    assert event.metadata.sequence == 0
    del message["extensions"]
    assert decode_event(encode(message)).metadata is None


@pytest.mark.parametrize(
    "updates",
    [
        {"schema_version": 2}, {"schema_version": True}, {"schema_version": 1.0},
        {"kind": "alert"}, {"taxonomy": "real"}, {"event_type": "other"},
        {"event_id": "évent"}, {"event_id": "_event"}, {"event_id": "a" * 65},
        {"event_id": "edge\n"}, {"source_id": "camera-1"}, {"session_id": "synthetic-"},
        {"start_ns": -1}, {"start_ns": False}, {"end_ns": 0}, {"end_ns": MAX_NS + 1},
        {"end_ns": 1.5}, {"end_ns": float("inf")}, {"end_ns": float("nan")},
        {"start_ns": 1_000_001}, {"evidence_frame_indexes": [0]},
        {"confidence": {"kind": "unknown", "value": 0}}, {"uncertainty": []},
        {"uncertainty": ["none_known", "synthetic_uncertainty"]}, {"uncertainty": [None]},
        {"uncertainty": "none_known"}, {"other": 1}, {"extensions": None},
        {"extensions": {"other.namespace": {}}},
        {"extensions": {"sanvic.synthetic": {"scenario_id": "https://x", "sequence": 0}}},
        {"extensions": {"sanvic.synthetic": {"scenario_id": "test", "sequence": True}}},
        {"extensions": {"sanvic.synthetic": {"scenario_id": "test", "sequence": -1}}},
        {"extensions": {"sanvic.synthetic": {"scenario_id": "test"}}},
        {"extensions": {"sanvic.synthetic": {"scenario_id": "test", "sequence": 0, "x": 1}}},
    ],
)
def test_strict_schema_rejection_does_not_consume_capacity(message, updates):
    queue = ReviewQueue(capacity=1)
    assert_error("invalid_message", queue.submit, encode(message | updates))
    assert queue.pending() == queue.audit_log() == ()
    assert queue.submit(encode(message)).state == "pending_review"


def test_invalid_json_and_duplicate_keys(message):
    payload = encode(message)
    for rejected in (
        "",
        bytearray(payload),
        b"\xff",
        b"\xef\xbb\xbf" + payload,
        b"{}",
        b"[]",
        payload + b"{}",
        payload.ljust(MAX_EVENT_BYTES + 1),
        b"[" * 1500 + b"]" * 1500,
        b"9" * 10_000,
        b'{"schema_version":1,' + payload[1:],
        payload.replace(b'"sequence": 0', b'"sequence": 0, "sequence": 0'),
        payload.replace(b'"sequence": 0', b'"sequence": 1e9999'),
    ):
        assert_error("invalid_message", decode_event, rejected)
    del message["uncertainty"]
    assert_error("invalid_message", decode_event, encode(message))


def test_fifo_saturation_and_replay_of_current_state():
    queue = ReviewQueue(capacity=2, clock_ns=lambda: 42)
    first, second, third = synthetic_events(3)
    later = queue.submit(second)
    earlier = queue.submit(first)
    assert queue.pending() == (later, earlier)
    assert queue.submit(encode(json.loads(second))) == later
    assert_error("queue_full", queue.submit, third)
    confirmed = queue.review(later.alert_id, 0, "confirmed_observation", "test-review", "visible_example")
    assert queue.submit(second) == confirmed
    assert queue.pending() == (earlier,)
    assert_error("queue_full", queue.submit, third)
    conflicting = json.loads(second) | {"uncertainty": ["synthetic_uncertainty"]}
    assert_error("id_conflict", queue.submit, encode(conflicting))
    assert queue.audit_log() == (confirmed.review,)
    assert len(queue.pending()) == 1


def test_event_id_is_global_across_sessions_and_sources(message):
    queue = ReviewQueue()
    accepted = queue.submit(encode(message))
    assert accepted.event_id == accepted.alert_id == message["event_id"]
    for changes in ({"source_id": "synthetic-other"}, {"session_id": "synthetic-other"}):
        assert_error("id_conflict", queue.submit, encode(message | changes))
    assert queue.pending() == (accepted,)


def test_manual_reviews_are_audited_in_commit_order_with_exact_replay():
    times = iter((500, 300))
    queue = ReviewQueue(clock_ns=lambda: next(times))
    first, second = [queue.submit(payload) for payload in synthetic_events(2)]
    dismiss = (second.alert_id, 0, "dismissed", "reviewer-1", "test_discard")
    discarded = queue.review(*dismiss)
    confirmed = queue.review(first.alert_id, 0, "confirmed_observation", "reviewer-2", "visible_example")
    assert queue.review(*dismiss) == discarded
    assert second.state == "pending_review" and second.revision == 0 and second.review is None
    assert not queue.pending()
    log = queue.audit_log()
    assert log == (discarded.review, confirmed.review)
    assert [entry.previous_state for entry in log] == ["pending_review", "pending_review"]
    assert [entry.state for entry in log] == ["dismissed", "confirmed_observation"]
    assert [entry.alert_id for entry in log] == [second.alert_id, first.alert_id]
    assert [entry.revision for entry in log] == [1, 1]
    assert [entry.audit_ref for entry in log] == ["reviewer-1", "reviewer-2"]
    assert [entry.reason_code for entry in log] == ["test_discard", "visible_example"]
    assert [entry.reviewed_at_ns for entry in log] == [500, 300]
    assert [entry.sequence for entry in log] == [1, 2]
    with pytest.raises(FrozenInstanceError):
        log[0].reason_code = "visible_example"
    assert queue.audit_log() == log
    assert_error("revision_conflict", queue.review, second.alert_id, 1, *dismiss[2:])
    assert_error("revision_conflict", queue.review, second.alert_id, 0, "dismissed", "other", "test_discard")
    assert_error("revision_conflict", queue.review, second.alert_id, 0, "dismissed", "reviewer-1", "insufficient_evidence")
    assert queue.audit_log() == log


@pytest.mark.parametrize(
    "changes",
    [
        {"alert_id": ""}, {"expected_revision": True}, {"expected_revision": -1},
        {"expected_revision": MAX_NS + 1}, {"decision": "pending_review"}, {"decision": []},
        {"audit_ref": "bad ref"}, {"reason_code": "visible_example"}, {"reason_code": []},
    ],
)
def test_invalid_review_has_no_side_effects(changes):
    queue = ReviewQueue()
    alert = queue.submit(next(synthetic_events(1)))
    args = {
        "alert_id": alert.alert_id, "expected_revision": 0, "decision": "dismissed",
        "audit_ref": "reviewer", "reason_code": "test_discard",
    }
    with pytest.raises(AlertError, match="^invalid_review$"):
        queue.review(**(args | changes))
    assert queue.pending() == (alert,)
    assert not queue.audit_log()


@pytest.mark.parametrize("bad_clock_value", [RuntimeError("an internal detail"), True, -1, MAX_NS + 1])
def test_processing_failure_is_atomic_and_retryable(bad_clock_value):
    times = iter((bad_clock_value, 60))

    def clock():
        value = next(times)
        if isinstance(value, Exception):
            raise value
        return value

    queue = ReviewQueue(clock_ns=clock)
    alert = queue.submit(next(synthetic_events(1)))
    valid = ("dismissed", "ref", "insufficient_evidence")
    assert_error("alert_not_found", queue.review, "unknown", 0, *valid)
    assert_error("revision_conflict", queue.review, alert.alert_id, 1, *valid)
    error = assert_error("processing_error", queue.review, alert.alert_id, 0, *valid)
    assert error.retryable
    assert queue.pending() == (alert,)
    assert not queue.audit_log()
    assert queue.review(alert.alert_id, 0, *valid).review.reviewed_at_ns == 60
    assert queue.audit_log()[0].sequence == 1


@pytest.mark.parametrize("same_command", [False, True])
def test_only_one_review_is_committed_by_concurrent_callers(same_command):
    queue = ReviewQueue(clock_ns=lambda: 100)
    alert = queue.submit(next(synthetic_events(1)))
    rendezvous = Barrier(2, timeout=5)

    def review(audit_ref):
        rendezvous.wait()
        try:
            return queue.review(alert.alert_id, 0, "dismissed", audit_ref, "test_discard")
        except AlertError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(review, ("same", "same" if same_command else "different")))

    assert len(queue.audit_log()) == 1
    if same_command:
        assert results[0] == results[1]
    else:
        assert results.count("revision_conflict") == 1
        assert any(getattr(result, "review", None) == queue.audit_log()[0] for result in results)


def test_concurrent_admission_is_idempotent_at_capacity():
    queue = ReviewQueue(capacity=1)
    payload = next(synthetic_events(1))
    rendezvous = Barrier(4, timeout=5)

    def submit(_):
        rendezvous.wait()
        return queue.submit(payload)

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(submit, range(4)))
    assert queue.pending() == (results[0],)
    assert all(result == results[0] for result in results)


def test_saturation_retains_only_accepted_records_for_the_queue_lifetime():
    queue = ReviewQueue(capacity=3, clock_ns=lambda: 100)
    for index, payload in enumerate(synthetic_events(300)):
        if index < 3:
            alert = queue.submit(payload)
            queue.review(alert.alert_id, 0, "dismissed", "ref", "test_discard")
        else:
            assert not assert_error("queue_full", queue.submit, payload).retryable
    assert queue.pending() == ()
    assert len(queue.audit_log()) == 3
    new_queue = ReviewQueue(capacity=3)
    assert new_queue.audit_log() == ()
    assert new_queue.submit(next(synthetic_events(1))).state == "pending_review"


@pytest.mark.parametrize("capacity", [0, -1, True, 1.5, None])
def test_invalid_capacity(capacity):
    with pytest.raises(ValueError, match="configuration"):
        ReviewQueue(capacity)


def test_simulator_reproduces_bytes_and_intervals_without_buffering():
    params = {"step_ns": 7, "scenario_id": "test-fixture", "uncertain_every": 2}
    payloads = list(synthetic_events(4, **params))
    assert payloads == list(synthetic_events(4, **params))
    events = [decode_event(payload) for payload in payloads]
    assert len({event.event_id for event in events}) == 4
    assert [event.start_ns for event in events] == [0, 7, 14, 21]
    assert [event.end_ns for event in events] == [7, 14, 21, 28]
    assert [event.metadata.sequence for event in events] == [0, 1, 2, 3]
    assert [event.uncertainty for event in events] == ["none_known", "synthetic_uncertainty"] * 2
    assert events[0].event_id != decode_event(next(synthetic_events(1, scenario_id="other"))).event_id
    assert next(synthetic_events(MAX_NS, step_ns=1)) == next(synthetic_events(1, step_ns=1))
    assert list(synthetic_events(0)) == []


@pytest.mark.parametrize(
    "params",
    [
        {"count": True}, {"count": -1}, {"count": 2, "step_ns": MAX_NS},
        {"step_ns": 0}, {"uncertain_every": True}, {"uncertain_every": -1},
        {"source_id": "webcam"}, {"session_id": "synthetic-"}, {"scenario_id": "a/b"},
    ],
)
def test_simulator_rejects_bad_configuration(params):
    with pytest.raises(ValueError, match="configuration"):
        next(synthetic_events(**({"count": 1} | params)))


def test_synthetic_pipeline_runs_with_only_the_standard_library():
    subprocess.run(
        [
            sys.executable, "-S", "-c",
            "from sanvic.alerts import ReviewQueue\n"
            "from sanvic.synthetic_alerts import synthetic_events\n"
            "queue = ReviewQueue()\n"
            "event = next(synthetic_events(1))\n"
            "alert = queue.submit(event)\n"
            "queue.review(alert.alert_id, 0, 'dismissed', 'ref', 'test_discard')\n"
            "assert queue.submit(event).state == 'dismissed'\n"
            "assert len(queue.audit_log()) == 1\n",
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=10,
    )
