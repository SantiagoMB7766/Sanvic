from collections import Counter
import json
import sys
from threading import Event
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")

from sanvic.local_ops import soak
from sanvic.local_ops.config import Config, OperationError, access_path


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


def test_interrupt_keeps_admitted_batch_and_skips_next_tick(tmp_path, monkeypatch):
    stop = Event()
    monkeypatch.setattr(soak.time, "sleep", lambda _: None)
    monkeypatch.setattr(soak.services, "token", lambda _, role: role)
    monkeypatch.setattr(soak, "_sample", lambda *_: {"elapsed_seconds": 0.0})

    def http(_port, _credential, payload):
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
