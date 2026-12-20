from collections import Counter
import json
import sys
from threading import Event
import time
from types import SimpleNamespace

import os

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sanvic.backend.api import create_app
from sanvic.backend.auth import new_credential
from sanvic.backend.config import Settings
from sanvic.local_ops import soak
from sanvic.local_ops.config import Config, OperationError, access_path, write_json
from sanvic.synthetic_alerts import synthetic_events


@pytest.fixture
def soak_credentials(tmp_path):
    if os.name != "posix":
        pytest.skip("POSIX supervisor credentials require uid and private modes")
    generation = tmp_path / "access-0000000000000000"
    generation.mkdir(mode=0o700)
    write_json(tmp_path / "access.json", generation.name)
    tokens = {}
    verifiers = []
    for role in ("reader", "ingest"):
        token, credential = new_credential(role, role, 600)
        tokens[role] = token
        verifiers.append(credential.model_dump() | {
            "token_sha256": credential.token_sha256.get_secret_value(),
        })
    verify_path = generation / "credentials.json"
    write_json(verify_path, verifiers)
    write_json(generation / "tokens.json", tokens)
    return tokens, verify_path, min(entry["expires_at_s"] for entry in verifiers)


def test_percentiles_can_report_an_unbounded_overflow():
    assert soak._percentiles(Counter()) == {"p50": None, "p95": None, "p99": None}
    assert soak._percentiles(Counter({3: 50, 7: 45, 10_001: 5})) == {
        "p50": 3, "p95": 7, "p99": None,
    }


def test_limits_reject_use_of_existing_state(tmp_path):
    with pytest.raises(OperationError, match="Presupuesto"):
        soak.measure(tmp_path, tmp_path, seconds=86_401, concurrency=2, profile="constant", max_mib=4)
    with pytest.raises(OperationError, match="Presupuesto"):
        soak.measure(tmp_path, tmp_path, seconds=10, concurrency=9, profile="constant", max_mib=4)
    (tmp_path / "existing").write_text("keep")
    with pytest.raises(OperationError, match="vacío"):
        soak.measure(tmp_path, tmp_path, seconds=10, concurrency=2, profile="variable", max_mib=4)
    assert (tmp_path / "existing").read_text() == "keep"


def test_interrupt_keeps_admitted_batch_and_skips_next_tick(tmp_path, monkeypatch, soak_credentials):
    stop = Event()
    monkeypatch.setattr(soak.time, "sleep", lambda _: None)
    monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": 0.0})

    def http(_port, _credential, payload, _expiry):
        if payload is not None:
            stop.set()
            return "write", "201", 1
        return "read", "200", 1

    monkeypatch.setattr(soak, "_http", http)
    child = SimpleNamespace(poll=lambda: None)
    result = soak._exercise(tmp_path, Config(), child, 60, 2, "constant", 24 * 1024**2, stop.is_set)
    assert result["termination"] == "interrupted"
    assert result["http"]["write"]["status_counts"] == {"201": 1}
    assert result["http"]["read"]["status_counts"] == {"200": 1}
    assert result["skipped_ticks"] == 0


@pytest.mark.parametrize(
    ("resume", "wall_jump", "reason", "reads", "skipped"),
    [(3, 0, "duration", 3, 2), (10, 10, "duration", 1, 3),
     (1, 4, "credentials_unavailable", 1, 0)],
)
def test_resume_or_clock_jump_does_not_send_expired_batches(
    tmp_path, monkeypatch, soak_credentials, resume, wall_jump, reason, reads, skipped,
):
    tokens, verify_path, expiry = soak_credentials
    with TestClient(create_app(Settings(tmp_path / "test.sqlite", verify_path)),
                    base_url="http://127.0.0.1") as client:
        # The wall clock and scheduler clock advance separately. Backend auth
        # still sees the actual verifier and enforces the real expiry and roles.
        initial_wall = expiry - 5
        clock = SimpleNamespace(elapsed=0, wall=initial_wall)
        monkeypatch.setattr(soak, "_soak_time", lambda: clock.elapsed)
        monkeypatch.setattr(time, "time", lambda: clock.wall)
        monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": clock.elapsed})

        def sleep(delay):
            elapsed = max(delay, resume - clock.elapsed)
            clock.elapsed += elapsed
            clock.wall = initial_wall + max(clock.elapsed, wall_jump)

        def request(_port, path, *, token, timeout, method="GET", body=None):
            headers = {"Authorization": f"Bearer {token}"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            response = client.request(method, path, content=body, headers=headers)
            return response.status_code, b""

        monkeypatch.setattr(time, "sleep", sleep)
        monkeypatch.setattr(soak.services, "request", request)
        child = SimpleNamespace(poll=lambda: None)
        result = soak._exercise(tmp_path, Config(), child, 4, 2, "constant", 24 * 1024**2, lambda: False)
        assert result["termination"] == reason
        assert result["skipped_ticks"] == skipped
        assert result["http"]["write"]["status_counts"] == {"201": 1}
        assert result["http"]["read"]["status_counts"] == {"200": reads}

        clock.wall = expiry - 1
        body = next(synthetic_events(1))
        assert request(0, "/api/v1/events", token=tokens["reader"], timeout=1, method="POST", body=body)[0] == 403
        clock.wall = expiry
        assert request(0, "/api/v1/alerts", token=tokens["reader"], timeout=1)[0] == 401
        assert request(0, "/api/v1/events", token=tokens["ingest"], timeout=1, method="POST", body=body)[0] == 401


def test_suspend_between_admission_and_worker_sends_nothing(tmp_path, monkeypatch, soak_credentials):
    tokens, verify_path, expiry = soak_credentials
    clock = SimpleNamespace(elapsed=0, wall=expiry - 2)
    monkeypatch.setattr(soak, "_soak_time", lambda: clock.elapsed)
    monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": clock.elapsed})
    monkeypatch.setattr(time, "time", lambda: clock.wall)
    sent = []
    monkeypatch.setattr(soak.services, "request", lambda *a, **k: sent.append(a) or (200, b""))
    real = soak._http

    def delayed(port, credential, payload, delay):
        clock.wall = expiry
        return real(port, credential, payload, delay)

    monkeypatch.setattr(soak, "_http", delayed)
    child = SimpleNamespace(poll=lambda: None)
    result = soak._exercise(tmp_path, Config(), child, 30, 3, "constant", 24 * 1024**2, lambda: False)
    assert result["termination"] == "credentials_unavailable"
    assert result["omitted_operations"] == {"read": 2, "write": 1}
    assert result["http"]["read"]["status_counts"] == {}
    assert result["http"]["write"]["status_counts"] == {}
    assert sent == []


def test_401_drains_batch_and_transport_is_counted_without_retries(tmp_path, monkeypatch, soak_credentials):
    monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": 0.0})

    def request(_port, _path, *, token, timeout, method="GET", body=None):
        if method == "POST":
            return 401, b""
        raise TimeoutError

    monkeypatch.setattr(soak.services, "request", request)
    child = SimpleNamespace(poll=lambda: None)
    result = soak._exercise(tmp_path, Config(), child, 30, 2, "constant", 24 * 1024**2, lambda: False)
    assert result["termination"] == "authentication_failed"
    assert result["http"]["write"]["status_counts"] == {"401": 1}
    assert result["http"]["read"]["status_counts"] == {"transport": 1}
    assert result["omitted_operations"] == {}
    assert result["skipped_ticks"] == 0


def test_401_takes_priority_over_omitted_operations_in_same_batch(tmp_path, monkeypatch, soak_credentials):
    monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": 0.0})

    def request(_port, _path, *, token, timeout, method="GET", body=None):
        return (401 if method == "POST" else 200), b""

    monkeypatch.setattr(soak.services, "request", request)
    real = soak._http

    def expiring_reads(port, credential, payload, expiry):
        if payload is not None:
            return real(port, credential, payload, expiry)
        return "read", "expired", 0

    monkeypatch.setattr(soak, "_http", expiring_reads)
    child = SimpleNamespace(poll=lambda: None)
    result = soak._exercise(tmp_path, Config(), child, 30, 3, "constant", 24 * 1024**2, lambda: False)
    assert result["termination"] == "authentication_failed"
    assert result["omitted_operations"] == {"read": 2}
    assert result["http"]["write"]["status_counts"] == {"401": 1}
    assert result["http"]["read"]["status_counts"] == {}


def test_suspend_during_storage_check_skips_batch(tmp_path, monkeypatch, soak_credentials):
    clock = SimpleNamespace(elapsed=0)
    monkeypatch.setattr(soak, "_soak_time", lambda: clock.elapsed)
    monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": clock.elapsed})

    def state_bytes(_state):
        clock.elapsed = 10
        return 0

    monkeypatch.setattr(soak, "_bytes", state_bytes)
    child = SimpleNamespace(poll=lambda: None)
    result = soak._exercise(tmp_path, Config(), child, 4, 2, "constant", 24 * 1024**2, lambda: False)
    assert result["termination"] == "duration"
    assert result["skipped_ticks"] == 4
    assert all(not counts["status_counts"] for counts in result["http"].values())


@pytest.mark.skipif(sys.platform not in ("darwin", "linux"), reason="POSIX supervisor")
def test_full_day_credentials_cover_setup(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "venv").symlink_to(sys.prefix, target_is_directory=True)
    state = tmp_path / "trial"
    state.mkdir()
    monkeypatch.setattr(soak.services, "installed_runtime", lambda _: {})

    def check_before_start(directory, _config):
        credentials = json.loads((access_path(directory) / "credentials.json").read_text())
        assert all(row["expires_at_s"] > time.time() + 86_400 for row in credentials)
        raise OperationError("stop after credential check")

    monkeypatch.setattr(soak.install, "initialize_db", check_before_start)
    with pytest.raises(OperationError, match="stop after credential check"):
        soak.measure(runtime, state, seconds=86_400, concurrency=4, profile="constant", max_mib=24)
