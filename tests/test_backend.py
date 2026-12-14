from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from threading import Barrier, Event
import time

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sanvic import synthetic_adapter
from sanvic.alerts import AlertError, MAX_EVENT_BYTES, ReviewRequest, decode_event
from sanvic.backend.__main__ import main
from sanvic.backend.api import create_app
from sanvic.backend.auth import PERMISSIONS, Authenticator
from sanvic.backend.config import Settings
from sanvic.backend.storage import Repository, StorageError
from sanvic.synthetic_alerts import synthetic_events


_API = "/api/v1"


def test_write_turn_fifo_after_rollback_and_timeout(tmp_path, monkeypatch):
    repo = Repository(Settings(tmp_path / "test.db", tmp_path / "access.json"))
    repo.initialize()
    waiting = Event()
    original = repo._changed.wait
    order = []

    def wait(timeout):
        waiting.set()
        return original(timeout)

    def write(i):
        with repo._transaction(write=True):
            order.append(i)
            if i == 1:
                raise ValueError("rollback")

    monkeypatch.setattr(repo._changed, "wait", wait)
    with ThreadPoolExecutor(2) as pool:
        with repo._transaction(write=True):
            first = pool.submit(write, 1)
            assert waiting.wait(2)
            waiting.clear()
            second = pool.submit(write, 2)
            assert waiting.wait(2)
            repo.healthy()
        with pytest.raises(ValueError, match="rollback"):
            first.result()
        second.result()
        with repo._transaction(write=True):
            with pytest.raises(StorageError, match="storage_unavailable"):
                pool.submit(write, 3).result(timeout=3)
    write(4)
    assert order == [1, 2, 4]


_REVIEW = {"expected_revision": 0, "decision": "confirmed_observation", "reason_code": "visible_example"}


@pytest.fixture
def local(tmp_path):
    settings = Settings(tmp_path / "synthetic.db", tmp_path / "credentials.json", retention_seconds=10)
    tokens = {role: sha256(f"synthetic-test-{role}".encode()).hexdigest() for role in (*PERMISSIONS, "other")}
    credentials = [
        {
            "principal": f"test-{role}", "role": "reviewer" if role == "other" else role,
            "token_sha256": sha256(token.encode()).hexdigest(),
            "expires_at_s": int(time.time()) + 600,
        }
        for role, token in tokens.items()
    ]
    settings.credentials_path.write_text(json.dumps(credentials), encoding="utf-8")
    headers = {
        role: {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        for role, token in tokens.items()
    }
    return settings, headers


def _client(settings, clock=lambda: 50_000_000_000):
    return TestClient(create_app(settings, clock_ns=clock), base_url="http://127.0.0.1")


def _send(client, headers, payload):
    return client.post(f"{_API}/events", content=payload, headers=headers["ingest"])


def _error(response, status, code):
    assert response.status_code == status
    assert response.json() == {
        "schema_version": 1, "kind": "error", "code": code,
        "retryable": status in (503, 507),
    }


@pytest.fixture
def shared_fixture():
    vector = Path(__file__).resolve().parents[1] / "docs/decisions/examples/synthetic-adapter-v1.json"
    return json.loads(vector.read_bytes())["fixture"]


def _adapter_payload(fixture):
    return json.dumps(fixture).encode()


@pytest.mark.parametrize("confirm_retry", [True, False])
def test_adapter_recovers_or_preserves_a_lost_commit(local, shared_fixture, monkeypatch, confirm_retry):
    settings, headers = local
    expected_event = synthetic_adapter.prepare_fixture(_adapter_payload(shared_fixture))[0]
    with _client(settings) as client:
        replies = []

        def post(port, token, body, timeout):
            assert body == expected_event.body
            authorization = headers["ingest"] if not replies or confirm_retry else {}
            reply = client.post(f"{_API}/events", content=body, headers=authorization)
            replies.append(reply)
            if len(replies) == 1:
                # The actual repository transaction finished before the client lost the response.
                assert reply.status_code == 201
                raise synthetic_adapter._TransportError(True)
            return reply.status_code, reply.content

        monkeypatch.setattr(synthetic_adapter, "_post", post)
        result = synthetic_adapter.deliver_fixture(
            _adapter_payload(shared_fixture), port=12345,
            ingest_token=headers["ingest"]["Authorization"].split()[1],
        )[0]
        alert = replies[0].json()
        if confirm_retry:
            assert result == {"sequence": 0, "result": "sent", "http_status": 200, "alert_id": alert["alert_id"]}
            assert replies[1].json() == alert
        else:
            assert replies[1].status_code == 401
            assert result == {"sequence": 0, "result": "delivery_failed", "code": "outcome_unknown"}
        assert client.get(f"{_API}/alerts", headers=headers["reader"]).json()["items"] == [alert]


def test_adapter_confirms_lost_commit_after_api_restart(local, shared_fixture, monkeypatch):
    settings, headers = local
    fixture = _adapter_payload(shared_fixture)
    expected_event = synthetic_adapter.prepare_fixture(fixture)[0]
    responses = []

    def post(_port, token, body, _timeout):
        assert body == expected_event.body
        # Close the first app before reporting the lost response. The retry
        # uses a fresh app and obtains its state from the same SQLite file.
        with _client(settings) as app:
            response = app.post(
                f"{_API}/events", content=body,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )
        responses.append(response)
        if len(responses) == 1:
            assert response.status_code == 201
            raise synthetic_adapter._TransportError(True)
        return response.status_code, response.content

    monkeypatch.setattr(synthetic_adapter, "_post", post)
    results = synthetic_adapter.deliver_fixture(
        fixture, port=12345, ingest_token=headers["ingest"]["Authorization"].split()[1],
    )
    assert [response.status_code for response in responses] == [201, 200]
    alert = responses[0].json()
    assert responses[1].json() == alert
    assert alert["event_id"] == expected_event.event.event_id
    alert_id = alert["alert_id"]
    assert results[0] == {"sequence": 0, "result": "sent", "http_status": 200, "alert_id": alert_id}

    with _client(settings) as app:
        assert app.get(f"{_API}/alerts", headers=headers["reader"]).json()["items"] == [alert]
        review_url = f"{_API}/alerts/{alert_id}/review"
        _error(app.post(review_url, json=_REVIEW, headers=headers["reader"]), 403, "forbidden")
        review = app.post(review_url, json=_REVIEW, headers=headers["reviewer"])
        assert review.status_code == 200
        assert (review.json()["state"], review.json()["revision"]) == ("confirmed_observation", 1)

    with _client(settings) as app:
        assert app.get(f"{_API}/alerts/{alert_id}", headers=headers["reader"]).json() == review.json()
        audit = app.get(f"{_API}/audit", headers=headers["admin"]).json()["items"]
        assert [(row["alert_id"], row["actor"], row["revision"]) for row in audit] == [
            (alert_id, "test-reviewer", 1),
        ]
    with closing(sqlite3.connect(settings.db_path)) as db:
        assert db.execute("SELECT COUNT(*) FROM events").fetchone() == (1,)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_adapter_generated_http_concurrent_conflicts_and_capacity(local, shared_fixture):
    settings, headers = local
    first = synthetic_adapter.prepare_fixture(_adapter_payload(shared_fixture))[0]
    shared_fixture["records"][0]["uncertainty"] = "synthetic_uncertainty"
    conflict = synthetic_adapter.prepare_fixture(_adapter_payload(shared_fixture))[0]
    shared_fixture["session_id"] = "synthetic-another-session"
    overflow = synthetic_adapter.prepare_fixture(_adapter_payload(shared_fixture))[0]
    assert first.event.event_id == conflict.event.event_id
    gate = Barrier(2, timeout=5)

    with _client(replace(settings, max_events=1)) as client, ThreadPoolExecutor(max_workers=2) as workers:
        def submit(entry):
            gate.wait()
            return _send(client, headers, entry.body)

        replies = list(workers.map(submit, (first, conflict)))
        assert sorted(reply.status_code for reply in replies) == [201, 409]
        _error(_send(client, headers, overflow.body), 507, "queue_full")
        winner = next(reply.json() for reply in replies if reply.status_code == 201)
        review_url = f"{_API}/alerts/{winner['alert_id']}/review"

        def review(role):
            gate.wait()
            return client.post(review_url, json=_REVIEW, headers=headers[role])

        decisions = list(workers.map(review, ("reviewer", "other")))
        assert sorted(decision.status_code for decision in decisions) == [200, 409]
        actor = "test-reviewer" if decisions[0].status_code == 200 else "test-other"
        audit = client.get(f"{_API}/audit", headers=headers["admin"]).json()["items"]
        assert [(row["alert_id"], row["actor"], row["revision"]) for row in audit] == [
            (winner["alert_id"], actor, 1),
        ]


def test_synthetic_mvp_v1_openapi_and_write_roles(local):
    settings, headers = local
    with _client(settings) as client:
        specification = client.get(f"{_API}/openapi.json").json()
        canonical = json.dumps(specification, sort_keys=True, indent=2, allow_nan=False) + "\n"
        assert sha256(canonical.encode()).hexdigest() == "411cf3873b3e4b9924352c99e275c7ace3a5c847619afe928938ec4da6818793"
        payload = next(synthetic_events(1))
        for role in ("reader", "reviewer", "admin", "eraser"):
            _error(client.post(f"{_API}/events", content=payload, headers=headers[role]), 403, "forbidden")
        created = _send(client, headers, payload)
        assert created.status_code == 201
        replay = _send(client, headers, payload)
        assert replay.status_code == 200 and replay.json() == created.json()


def test_full_flow_restart_and_permission_boundaries(local, shared_fixture):
    settings, headers = local
    end_ns = 2**53 + 1
    shared_fixture["end_ns"] = end_ns
    shared_fixture["records"] = [shared_fixture["records"][0] | {
        "end_ns": end_ns, "uncertainty": "synthetic_uncertainty",
    }]
    payload = synthetic_adapter.prepare_fixture(_adapter_payload(shared_fixture))[0].body
    with _client(settings) as client:
        assert client.get(f"{_API}/health").json()["status"] == "ok"
        response = _send(client, headers, payload)
        assert response.status_code == 201
        initial = response.json()
        assert initial["end_ns"] == "9007199254740993"
        assert initial["state"] == "pending_review"
        assert initial["uncertainty"] == "synthetic_uncertainty"
        assert initial["event_id"] == decode_event(payload).event_id
        endpoint = f"{_API}/alerts/{initial['alert_id']}"
        command = f"{endpoint}/review"
        _error(client.get(endpoint), 401, "unauthenticated")
        _error(client.get(endpoint, headers=headers["ingest"]), 403, "forbidden")
        _error(client.post(command, json=_REVIEW, headers=headers["reader"]), 403, "forbidden")
        reviewed = client.post(command, json=_REVIEW, headers=headers["reviewer"]).json()
        assert reviewed["state"] == "confirmed_observation"
        assert reviewed["revision"] == 1
        assert "actor" not in reviewed["review"]
        _error(client.post(command, json=_REVIEW, headers=headers["other"]), 409, "revision_conflict")
        _error(client.get(f"{_API}/audit", headers=headers["reviewer"]), 403, "forbidden")
        _error(client.delete(endpoint, headers=headers["admin"]), 403, "forbidden")

    with _client(settings) as restarted:
        assert restarted.get(endpoint, headers=headers["reader"]).json() == reviewed
        replay = _send(restarted, headers, json.dumps(json.loads(payload)).encode())
        assert replay.status_code == 200 and replay.json() == reviewed
        assert restarted.post(command, json=_REVIEW, headers=headers["reviewer"]).json() == reviewed
        audit = restarted.get(f"{_API}/audit", headers=headers["admin"]).json()["items"]
        assert len(audit) == 1
        assert audit[0]["actor"] == "test-reviewer"
        assert audit[0]["previous_state"] == "pending_review"
        assert audit[0]["reviewed_at_ns"] == "50000000000"
        assert audit[0]["alert_id"] == initial["alert_id"]
        assert restarted.get(f"{_API}/alerts?state=pending_review", headers=headers["reader"]).json()["items"] == []


def test_admission_order_pagination_capacity_and_conflict(local):
    settings, headers = local
    first, second, third = synthetic_events(3)
    with _client(replace(settings, max_events=2)) as client:
        later = _send(client, headers, second).json()
        earlier = _send(client, headers, first).json()
        page = client.get(f"{_API}/alerts?limit=1", headers=headers["reader"]).json()
        assert page["items"] == [later]
        assert page["next_cursor"].isdigit()
        page = client.get(
            f"{_API}/alerts", params={"cursor": page["next_cursor"], "limit": 1}, headers=headers["reader"],
        ).json()
        assert page["items"] == [earlier] and page["next_cursor"] is None
        _error(_send(client, headers, third), 507, "queue_full")
        assert _send(client, headers, second).json() == later
        conflicting = json.loads(first) | {"uncertainty": ["synthetic_uncertainty"]}
        _error(_send(client, headers, json.dumps(conflicting).encode()), 409, "id_conflict")


def test_retention_and_manual_delete_verify_related_rows_and_do_not_reuse_alert_id(local, shared_fixture):
    settings, headers = local
    now = [50_000_000_000]
    expired = synthetic_adapter.prepare_fixture(_adapter_payload(shared_fixture))[0].body
    survivor = synthetic_adapter.prepare_fixture(_adapter_payload(
        shared_fixture | {"session_id": "synthetic-retention-survivor"},
    ))[0].body
    with _client(settings, lambda: now[0]) as client:
        old = _send(client, headers, expired).json()["alert_id"]
        old_url = f"{_API}/alerts/{old}"
        assert client.post(f"{old_url}/review", json=_REVIEW, headers=headers["reviewer"]).status_code == 200
        now[0] += 1_000_000_000
        new = _send(client, headers, survivor).json()["alert_id"]
        now[0] += 9_000_000_000
        purge_url = f"{_API}/retention/purge"
        _error(client.post(purge_url, headers=headers["admin"]), 403, "forbidden")
        purged = client.post(purge_url, headers=headers["eraser"]).json()
        assert (purged["events_deleted"], purged["reviews_deleted"]) == (1, 1)
        assert client.get(f"{_API}/audit", headers=headers["admin"]).json()["items"] == []
        _error(client.get(old_url, headers=headers["reader"]), 404, "alert_not_found")
        assert client.get(f"{_API}/alerts/{new}", headers=headers["reader"]).status_code == 200
        replay = _send(client, headers, expired)
        assert replay.status_code == 201 and replay.json()["alert_id"] != old
        _error(client.post(f"{old_url}/review", json=_REVIEW, headers=headers["reviewer"]), 404, "alert_not_found")
        new_url = f"{_API}/alerts/{new}"
        assert client.delete(new_url, headers=headers["eraser"]).json()["events_deleted"] == 1
        assert client.delete(new_url, headers=headers["eraser"]).json()["events_deleted"] == 0
    with closing(sqlite3.connect(settings.db_path)) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0


def test_startup_purges_expired_records(local):
    settings, headers = local
    with _client(settings) as client:
        assert _send(client, headers, next(synthetic_events(1))).status_code == 201
    with _client(settings, lambda: 60_000_000_000) as restarted:
        assert restarted.get(f"{_API}/alerts", headers=headers["reader"]).json()["items"] == []


def test_migration_is_repeatable_and_refuses_unknown_db(local):
    settings, _ = local
    repo = Repository(settings)
    repo.initialize()
    repo.initialize()
    with closing(sqlite3.connect(settings.db_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA application_id").fetchone()[0] == 0x53414E56
        db.execute("PRAGMA user_version = 2")
    with pytest.raises(StorageError, match="incompatible_schema"):
        repo.initialize()
    other = settings.db_path.with_name("unrelated.db")
    with closing(sqlite3.connect(other)) as db:
        db.execute("CREATE TABLE unrelated (id INTEGER)")
    with pytest.raises(StorageError, match="incompatible_schema"):
        Repository(replace(settings, db_path=other)).initialize()
    with closing(sqlite3.connect(other)) as db:
        assert db.execute("SELECT name FROM sqlite_master").fetchall() == [("unrelated",)]


def test_failed_migration_rolls_back_ddl_and_version(local, monkeypatch):
    from sanvic.backend import storage

    settings, _ = local
    with monkeypatch.context() as patch:
        patch.setattr(storage, "_MIGRATIONS", (("CREATE TABLE tmp_migration (id INTEGER)", "invalid sql"),))
        with pytest.raises(StorageError, match="storage_unavailable"):
            Repository(settings).initialize()
    with closing(sqlite3.connect(settings.db_path)) as db:
        assert db.execute("SELECT name FROM sqlite_master").fetchall() == []
        assert db.execute("PRAGMA user_version").fetchone()[0] == 0
        assert db.execute("PRAGMA application_id").fetchone()[0] == 0
    Repository(settings).initialize()


def test_rollback_after_review_insert_leaves_no_state_or_audit(local):
    settings, _ = local
    repo = Repository(settings)
    repo.initialize()
    stored, _ = repo.submit(decode_event(next(synthetic_events(1))))
    command = ReviewRequest(stored.alert_id, 0, "dismissed", "test-reviewer", "test_discard")
    # Repository bindings must also be safe when called independently of HTTP validation.
    injected_id = "' OR 1 = 1 --"
    with pytest.raises(AlertError, match="^alert_not_found$"):
        repo.get(injected_id)
    assert repo.delete(injected_id).events == 0
    with closing(sqlite3.connect(settings.db_path)) as db:
        db.execute("""CREATE TRIGGER reject_review AFTER INSERT ON reviews
                      BEGIN SELECT RAISE(FAIL, 'test internal detail'); END""")
    with pytest.raises(StorageError, match="^storage_unavailable$"):
        repo.review(command)
    assert repo.get(stored.alert_id).alert.state == "pending_review"
    assert repo.audit(0, 10) == []
    with closing(sqlite3.connect(settings.db_path)) as db:
        db.execute("DROP TRIGGER reject_review")
    assert repo.review(command).alert.state == "dismissed"
    assert len(repo.audit(0, 10)) == 1


def test_concurrent_admission_and_review_via_independent_connections(local):
    settings, _ = local
    repo = Repository(settings)
    repo.initialize()
    event = decode_event(next(synthetic_events(1)))
    gate = Barrier(2, timeout=5)

    def submit(_):
        gate.wait()
        return Repository(settings).submit(event)

    def review(actor):
        gate.wait()
        try:
            return Repository(settings).review(ReviewRequest(
                alert_id, 0, "dismissed", actor, "test_discard",
            )).alert.state
        except AlertError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(submit, range(2)))
        assert sorted(created for _, created in results) == [False, True]
        alert_id = results[0][0].alert_id
        assert alert_id == results[1][0].alert_id
        assert sorted(workers.map(review, ("test-one", "test-two"))) == ["dismissed", "revision_conflict"]
    assert len(repo.audit(0, 10)) == 1


def test_sqlite_page_limit_and_write_failure_leave_store_usable(local):
    settings, _ = local
    settings = replace(settings, max_db_mib=1, max_events=100_000)
    repo = Repository(settings)
    repo.initialize()
    first_id = None
    for payload in synthetic_events(10_000):
        event = decode_event(payload)
        try:
            row, _ = repo.submit(event)
            first_id = first_id or row.alert_id
        except StorageError as exc:
            assert exc.code in ("storage_full", "storage_unavailable")
            break
    else:
        pytest.fail("database did not enforce the page limit")
    assert settings.db_path.stat().st_size <= 1024**2
    assert first_id is not None
    assert repo.get(first_id).alert.state == "pending_review"
    assert repo.delete(first_id).events == 1


def test_strict_http_validation_and_openapi(local):
    settings, headers = local
    payload = next(synthetic_events(1))
    with _client(settings) as client:
        event_url = f"{_API}/events"
        _error(client.post(event_url, content=payload), 401, "unauthenticated")
        _error(client.post(event_url, content=payload, headers=headers["reader"]), 403, "forbidden")
        _error(client.post(event_url, content=payload, headers=headers["ingest"] | {"Content-Type": "text/plain"}),
               415, "unsupported_media_type")
        _error(client.post(event_url, content=payload, headers=headers["ingest"] | {"Content-Encoding": "gzip"}),
               415, "unsupported_media_type")
        _error(_send(client, headers, b'{"schema_version":1,' + payload[1:]), 400, "invalid_message")
        _error(_send(client, headers, b"x" * (MAX_EVENT_BYTES + 1)), 413, "body_too_large")
        _error(client.post(event_url, content=iter((b"x" * MAX_EVENT_BYTES, b"x")), headers=headers["ingest"]),
               413, "body_too_large")
        _error(client.get(f"{_API}/alerts/a%27%20OR%201%3D1", headers=headers["reader"]), 422, "invalid_request")
        for query in ("limit=0", "limit=101", "cursor=9223372036854775808", "limit=1&limit=2", "sql=bad"):
            _error(client.get(f"{_API}/alerts?{query}", headers=headers["reader"]), 422, "invalid_request")
        _error(client.get(f"{_API}/health", headers={"Host": "invalid.local"}), 400, "invalid_host")
        _error(client.get(event_url), 405, "method_not_allowed")
        _error(client.get("/docs"), 404, "not_found")

        schema = client.get(f"{_API}/openapi.json").json()
        operation = schema["paths"][event_url]["post"]
        assert operation["security"] == [{"HTTPBearer": []}]
        assert operation["responses"]["422"]["content"]["application/json"]["schema"]["$ref"].endswith("ErrorResponse")
        example = operation["requestBody"]["content"]["application/json"]["example"]
        assert example["confidence"] == {"kind": "unknown", "value": None}
        row = _send(client, headers, json.dumps(example).encode()).json()
        review_url = f"{_API}/alerts/{row['alert_id']}/review"
        for data in (_REVIEW | {"audit_ref": "fake"}, _REVIEW | {"expected_revision": True},
                     _REVIEW | {"reason_code": "test_discard"}):
            _error(client.post(review_url, json=data, headers=headers["reviewer"]), 400, "invalid_review")
        duplicate = b'{"expected_revision":0,' + json.dumps(_REVIEW).encode()[1:]
        _error(client.post(review_url, content=duplicate, headers=headers["reviewer"]), 400, "invalid_review")
        assert client.get(f"{_API}/audit", headers=headers["admin"]).json()["items"] == []


def test_credentials_expiry_revocation_and_safe_provisioning(local, capsys):
    settings, headers = local
    data = json.loads(settings.credentials_path.read_text(encoding="utf-8"))
    data[0]["expires_at_s"] = 1
    settings.credentials_path.write_text(json.dumps(data), encoding="utf-8")
    with _client(settings) as client:
        response = _send(client, headers, next(synthetic_events(1)))
        _error(response, 401, "unauthenticated")
        assert response.headers["WWW-Authenticate"] == "Bearer"
        _error(client.get(f"{_API}/alerts", headers=[("Authorization", headers["reader"]["Authorization"])] * 2),
               401, "unauthenticated")
    settings.credentials_path.write_text(json.dumps(data[2:]), encoding="utf-8")
    with _client(settings) as client:
        _error(client.get(f"{_API}/alerts", headers=headers["reader"]), 401, "unauthenticated")

    provisioned = settings.credentials_path.with_name("other-credentials.json")
    cli = ["provision", "--credentials", str(provisioned), "--identity", "demo:reader"]
    assert main(cli) == 0
    token = json.loads(capsys.readouterr().out)["demo"]
    verifier_file = provisioned.read_text(encoding="utf-8")
    assert token not in verifier_file
    if os.name == "posix":
        assert provisioned.stat().st_mode & 0o077 == 0
    assert Authenticator(provisioned).authenticate(token).principal == "demo"
    with pytest.raises(SystemExit) as exc:
        main(cli)
    assert exc.value.code == 2 and token not in capsys.readouterr().err
    assert provisioned.read_text(encoding="utf-8") == verifier_file


def test_database_outage_has_versioned_error_without_path(local):
    settings, headers = local
    with _client(settings) as client:
        settings.db_path.rename(settings.db_path.with_name("unavailable.db"))
        _error(client.get(f"{_API}/health"), 503, "storage_unavailable")
        _error(_send(client, headers, next(synthetic_events(1))), 503, "storage_unavailable")


def test_held_sqlite_writer_is_unavailable_not_capacity(local):
    settings, headers = local
    payload = next(synthetic_events(1))
    with _client(replace(settings, max_events=1)) as client:
        with closing(sqlite3.connect(settings.db_path, isolation_level=None)) as locker:
            assert locker.execute("PRAGMA journal_mode").fetchone() == ("delete",)
            locker.execute("BEGIN IMMEDIATE")
            _error(_send(client, headers, payload), 503, "storage_unavailable")
            assert locker.execute("SELECT COUNT(*) FROM events").fetchone() == (0,)
            locker.rollback()
        assert _send(client, headers, payload).status_code == 201
        assert _send(client, headers, payload).status_code == 200
        overflow = next(synthetic_events(1, session_id="synthetic-overflow"))
        _error(_send(client, headers, overflow), 507, "queue_full")
