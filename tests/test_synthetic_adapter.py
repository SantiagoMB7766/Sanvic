import copy
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from threading import Thread
import time

import pytest

from sanvic import synthetic_adapter as adapter
from sanvic.synthetic_alerts import synthetic_events


_VECTOR = Path(__file__).resolve().parents[1] / "docs/decisions/examples/synthetic-adapter-v1.json"
_TOKEN = "a" * 64
_ALERT = "0123456789abcdef" * 2


@pytest.fixture
def vector():
    return json.loads(_VECTOR.read_bytes())


def _encode(data):
    return json.dumps(data).encode()


def _confirmation(entry, **changes):
    event = entry.event
    return _encode({
        "schema_version": 1, "kind": "alert", "alert_id": _ALERT,
        "event_id": event.event_id, "source_id": event.source_id, "session_id": event.session_id,
        "event_type": event.event_type, "start_ns": str(event.start_ns), "end_ns": str(event.end_ns),
        "admitted_at_ns": "100", "uncertainty": event.uncertainty, "scenario_id": event.metadata.scenario_id,
        "scenario_sequence": str(entry.sequence), "state": "pending_review", "revision": 0, "review": None,
    } | changes)


def _deliver(payload):
    return adapter.deliver_fixture(payload, port=18080, ingest_token=_TOKEN)


def _no_post(*_):
    pytest.fail("No debe existir ningún POST")


def test_shared_vector_and_generator_preserve_mapping(monkeypatch, vector):
    fixture = vector["fixture"]
    event, *omissions = adapter.prepare_fixture(_encode(fixture))
    assert json.loads(event.body) == vector["expected_event"]
    assert event.body == next(synthetic_events(
        1, source_id=fixture["source_id"], session_id=fixture["session_id"],
        scenario_id=fixture["scenario_id"], step_ns=1_000_000_000,
    ))
    posted = []

    def post(port, token, body, timeout):
        assert (port, token, timeout) == (18080, _TOKEN, 5)
        posted.append(body)
        return 201, _confirmation(event)

    monkeypatch.setattr(adapter, "_post", post)
    assert _deliver(_encode(fixture)) == [
        {"sequence": 0, "result": "sent", "http_status": 201, "alert_id": _ALERT},
        *({"sequence": row.sequence, "result": "not_sent", "status": row.status, "reason": row.reason}
          for row in omissions),
    ]
    assert posted == [event.body]


@pytest.mark.parametrize("status", [200, 201])
def test_distinct_events_cannot_share_an_acknowledgement(monkeypatch, vector, status):
    fixture = vector["fixture"]
    for i in (2, 4, 5):
        fixture["records"][i].update(status="event")
        fixture["records"][i].pop("reason", None)
    payload = _encode(fixture)
    prepared = adapter.prepare_fixture(payload)
    seen = []

    def post(port, token, body, timeout):
        assert len(seen) < 3, "A conflicting acknowledgement must stop later POSTs"
        index, alert_id = [(0, _ALERT), (2, "f"*32), (4, _ALERT)][len(seen)]
        assert body == prepared[index].body
        seen.append(index)
        return status, _confirmation(prepared[index], alert_id=alert_id)

    monkeypatch.setattr(adapter, "_post", post)
    results = _deliver(payload)
    assert seen == [0, 2, 4]
    for i in (0, 4):
        assert results[i] == {"sequence": i, "result": "delivery_failed", "code": "outcome_unknown"}
    assert results[2]["result"] == "sent"
    assert results[1]["result"] == results[3]["result"] == "not_sent"
    assert results[5] == {"sequence": 5, "result": "not_attempted"}


def test_readback_requires_exact_pending_detail_even_for_an_addressable_id(vector):
    payload = _encode(vector["fixture"])
    entry = adapter.prepare_fixture(payload)[0]
    sent = {"sequence": 0, "result": "sent", "http_status": 201, "alert_id": _ALERT}
    detail = _confirmation(entry)
    assert adapter.pending_review_id(payload, sent, detail) == _ALERT
    for edit in [{"sequence": False}, {"sequence": 1}, {"sequence": -1}, {"sequence": 6},
                 {"alert_id": "b"*32}, {"http_status": 201.0}, {"result": "not_attempted"}]:
        assert adapter.pending_review_id(payload, sent | edit, detail) is None
    for body in [b"", b"{}", detail + detail, _confirmation(entry, alert_id="b"*32),
                 _confirmation(entry, uncertainty="synthetic_uncertainty"),
                 _confirmation(entry, start_ns="1"), _confirmation(entry, session_id="synthetic-other")]:
        assert adapter.pending_review_id(payload, sent, body) is None
    with pytest.raises(adapter.FixtureError):
        adapter.pending_review_id(b"{}", sent, detail)


@pytest.mark.parametrize(("field", "value", "code"), [
    ("schema_version", 2, "unsupported_version"), ("kind", "other", "unsupported_version"),
    ("schema_version", True, "invalid_fixture"), ("time_basis", "wall", "invalid_fixture"),
    ("end_ns", 2**63, "invalid_fixture"), ("end_ns", 6_000_000_001, "invalid_fixture"),
    ("source_id", "synthetic-", "invalid_fixture"), ("source_id", "ordinary", "invalid_fixture"),
    ("session_id", "synthetic-x/x", "invalid_fixture"), ("session_id", "synthetic-é", "invalid_fixture"),
    ("scenario_id", "", "invalid_fixture"), ("scenario_id", "-starts-with-dash", "invalid_fixture"),
    ("scenario_id", "x" * 65, "invalid_fixture"), ("event_id", "override", "invalid_fixture"),
    ("records", [], "invalid_fixture"), ("records", None, "invalid_fixture"),
])
def test_outer_validation_precedes_all_http(monkeypatch, vector, field, value, code):
    monkeypatch.setattr(adapter, "_post", _no_post)
    with pytest.raises(adapter.FixtureError, match=f"^{code}$"):
        _deliver(_encode(vector["fixture"] | {field: value}))


@pytest.mark.parametrize(("field", "value"), [
    ("sequence", 0), ("sequence", True), ("start_ns", 4_999_999_999), ("start_ns", 5_000_000_001),
    ("end_ns", 5_000_000_000), ("end_ns", True), ("end_ns", -1), ("end_ns", 6e9),
    ("end_ns", float("nan")), ("end_ns", float("inf")), ("end_ns", float("-inf")),
    ("status", []), ("status", "negative"), ("reason", "inference_failed"),
    ("reason", None), ("uncertainty", "none_known"), ("details", "ignored?"),
])
def test_bad_last_record_rejects_whole_fixture(monkeypatch, vector, field, value):
    monkeypatch.setattr(adapter, "_post", _no_post)
    vector["fixture"]["records"][-1][field] = value
    with pytest.raises(adapter.FixtureError, match="^invalid_fixture$"):
        _deliver(_encode(vector["fixture"]))


@pytest.mark.parametrize("missing", ["source_id", "schema_version", "reason", "sequence"])
def test_missing_fields(monkeypatch, vector, missing):
    monkeypatch.setattr(adapter, "_post", _no_post)
    fixture = vector["fixture"]
    owner = fixture if missing in fixture else fixture["records"][-1]
    del owner[missing]
    with pytest.raises(adapter.FixtureError, match="^invalid_fixture$"):
        _deliver(_encode(fixture))


def test_wire_validation_and_exact_size_before_parser(monkeypatch, vector):
    monkeypatch.setattr(adapter, "_post", _no_post)
    fixture = vector["fixture"]
    payload = _encode(fixture)
    for bad in (
        b"\xff", b'{"a":' + b"[" * 1500 + b"]" * 1500 + b"}",
        payload.replace(b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1', 1),
        payload.replace(b'"sequence": 1', b'"sequence": 1, "sequence": 1', 1),
        payload.replace(b'6000000000', b'9' * 30, 1),
        _encode(vector),
    ):
        with pytest.raises(adapter.FixtureError, match="^invalid_fixture$"):
            _deliver(bad)
    assert len(adapter.prepare_fixture(payload.ljust(64 * 1024))) == 6
    monkeypatch.setattr(adapter, "decode_message", _no_post)
    with pytest.raises(adapter.FixtureError, match="^invalid_fixture$"):
        _deliver(payload.ljust(64 * 1024 + 1))


def test_no_event_and_record_count_boundary(monkeypatch, vector):
    monkeypatch.setattr(adapter, "_post", _no_post)
    fixture = vector["fixture"]
    fixture["records"][0].update(status="observation", reason="signal_only")
    results = _deliver(_encode(fixture))
    assert len(results) == 6
    assert {row["result"] for row in results} == {"not_sent"}
    assert [row["status"] for row in results] == [
        "observation", "observation", "skipped", "gap", "error", "abstain",
    ]
    fixture["records"] = [
        {"sequence": i, "start_ns": i, "end_ns": i + 1, "status": "gap", "reason": "capture_gap"}
        for i in range(257)
    ]
    with pytest.raises(adapter.FixtureError, match="^invalid_fixture$"):
        _deliver(_encode(fixture | {"end_ns": 257}))
    fixture["records"].pop()
    assert len(_deliver(_encode(fixture | {"end_ns": 256}))) == 256


def test_clock_reset_and_exact_int64_translation(vector):
    fixture = vector["fixture"]
    fixture["scenario_id"] = "x" * 64
    fixture["records"] = [
        {"sequence": 0, "start_ns": 0, "end_ns": 2**53 + 1, "status": "gap", "reason": "capture_gap"},
        {"sequence": 1, "start_ns": 2**53 + 1, "end_ns": 2**63 - 1, "status": "event",
         "uncertainty": "synthetic_uncertainty"},
    ]
    fixture["end_ns"] = 2**63 - 1
    _, event = adapter.prepare_fixture(_encode(fixture))
    assert (event.event.start_ns, event.event.end_ns) == (2**53 + 1, 2**63 - 1)
    altered = copy.deepcopy(fixture)
    altered["records"][1]["uncertainty"] = "none_known"
    _, conflicting = adapter.prepare_fixture(_encode(altered))
    assert conflicting.event.event_id == event.event.event_id and conflicting.body != event.body
    reset = adapter.prepare_fixture(_encode(fixture | {"session_id": "synthetic-reset"}))[1]
    assert reset.event.event_id != event.event.event_id
    assert adapter._confirmation(_confirmation(event), event, 201) == _ALERT


@pytest.mark.parametrize(("statuses", "expected"), [
    ((408, 503, 200), "sent"), ((503, 408, 503), "outcome_unknown"),
    ((408, 408, 408), "http_rejected"), ((503, 503, 503), "outcome_unknown"),
    ((503, 403), "outcome_unknown"), ((503, 507), "outcome_unknown"),
    ((408, 503, 409), "outcome_unknown"), ((503, 200), "sent"),
    ((409,), "id_conflict"), ((507,), "capacity"), ((401,), "http_rejected"),
    ((403,), "http_rejected"), ((307,), "http_rejected"), ((500,), "http_rejected"),
    ((None, 401), "outcome_unknown"), ((None, 507), "outcome_unknown"),
    ((None, None, None), "outcome_unknown"), ((None, 200), "sent"),
])
def test_delivery_policy_preserves_bytes_and_uncertainty(monkeypatch, vector, statuses, expected):
    payload = _encode(vector["fixture"])
    entry = adapter.prepare_fixture(payload)[0]
    attempts, waits = [], []

    def post(port, token, body, timeout):
        status = statuses[len(attempts)]
        attempts.append(body)
        if status is None:
            raise adapter._TransportError(True)
        return status, _confirmation(entry) if status == 200 else b"unexpected body"

    monkeypatch.setattr(adapter, "_post", post)
    monkeypatch.setattr(adapter.time, "sleep", waits.append)
    results = _deliver(payload)
    if expected == "sent":
        assert results[0] == {"sequence": 0, "result": "sent", "http_status": 200, "alert_id": _ALERT}
    else:
        assert results[0] == {"sequence": 0, "result": "delivery_failed", "code": expected}
    assert attempts == [entry.body] * len(statuses)
    assert waits == [0.25, 0.5][:len(statuses) - 1]


@pytest.mark.parametrize("changes", [
    {"event_id": "wrong"}, {"alert_id": "bad/id"}, {"revision": True}, {"review": {}},
    {"scenario_sequence": 0}, {"admitted_at_ns": "9223372036854775808"}, {"end_ns": "001000000000"},
    {"schema_version": 2}, {"extra_field": "x"}, {"state": ["pending_review"]},
])
def test_malformed_success_stops_with_uncertain_outcome(monkeypatch, vector, changes):
    payload = _encode(vector["fixture"])
    entry = adapter.prepare_fixture(payload)[0]
    attempts = []

    def post(port, token, body, timeout):
        attempts.append(body)
        return 201, _confirmation(entry, **changes)

    monkeypatch.setattr(adapter, "_post", post)
    assert _deliver(payload)[0]["code"] == "outcome_unknown"
    assert attempts == [entry.body]


@pytest.mark.parametrize("status", [200, 201])
@pytest.mark.parametrize("invalid", ["test-alert", "a"*31, "a"*33, "A"*32, "g"*32, None])
def test_unaddressable_alert_does_not_confirm_delivery(monkeypatch, vector, status, invalid):
    payload = _encode(vector["fixture"])
    entry = adapter.prepare_fixture(payload)[0]
    replies = iter([(status, _confirmation(entry, alert_id=invalid))])
    monkeypatch.setattr(adapter, "_post", lambda *_: next(replies))
    assert _deliver(payload)[0] == {
        "sequence": 0, "result": "delivery_failed", "code": "outcome_unknown",
    }


def test_confirmed_ambiguous_and_subsequent_records(monkeypatch, vector):
    fixture = vector["fixture"]
    for index in (1, 2):
        row = fixture["records"][index]
        del row["reason"]
        row["status"] = "event"
    fixture["records"][-1].update(status="observation", reason="no_detections")
    payload = _encode(fixture)
    first, second, *_ = adapter.prepare_fixture(payload)
    posted = []

    def post(port, token, body, timeout):
        posted.append(body)
        if len(posted) == 1:
            return 201, _confirmation(first)
        if len(posted) == 2:
            raise adapter._TransportError(True)
        return 401, b""

    monkeypatch.setattr(adapter, "_post", post)
    monkeypatch.setattr(adapter.time, "sleep", lambda _: None)
    results = _deliver(payload)
    assert [row["result"] for row in results] == [
        "sent", "delivery_failed", "not_attempted", "not_sent", "not_sent", "not_sent",
    ]
    assert results[1]["code"] == "outcome_unknown"
    assert [(row["status"], row["reason"]) for row in results[3:]] == [
        ("gap", "capture_gap"), ("error", "inference_failed"), ("observation", "no_detections"),
    ]
    assert posted == [first.body, second.body, second.body]


def test_monotonic_event_deadline_clips_attempt_and_stops_retries(monkeypatch, vector):
    clock = [0.0]
    timeouts = []

    def slow_post(port, token, body, timeout):
        timeouts.append(timeout)
        clock[0] += 29.0 if len(timeouts) == 1 else timeout
        raise adapter._TransportError(True)

    monkeypatch.setattr(adapter.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(adapter.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + delay))
    monkeypatch.setattr(adapter, "_post", slow_post)
    assert _deliver(_encode(vector["fixture"]))[0]["code"] == "outcome_unknown"
    assert timeouts == [5, 0.75]


def test_attempt_deadline_interrupts_a_trickling_response():
    class SlowHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(201)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "200")
            self.end_headers()
            try:
                for _ in range(200):
                    self.wfile.write(b"x")
                    time.sleep(0.01)
            except OSError:
                pass

    with HTTPServer(("127.0.0.1", 0), SlowHandler) as server:
        worker = Thread(target=server.handle_request)
        worker.start()
        try:
            started = time.monotonic()
            with pytest.raises(adapter._TransportError) as error:
                adapter._post(server.server_port, _TOKEN, b"{}", 0.15)
            assert error.value.may_have_written
            assert time.monotonic() - started < 1.5
        finally:
            worker.join(timeout=3)
