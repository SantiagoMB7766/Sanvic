from dataclasses import asdict
import json
import socket
import sys

import pytest

pytest.importorskip("fastapi")
pytestmark = pytest.mark.skipif(sys.platform not in ("darwin", "linux"), reason="POSIX supervisor")

from sanvic.local_ops import loadtest
from sanvic.local_ops.config import Config, OperationError, private_directory, write_json


@pytest.fixture
def load_state(tmp_path):
    state = private_directory(tmp_path / "instance")
    with socket.socket() as first, socket.socket() as second:
        for sock in (first, second):
            sock.bind(("127.0.0.1", 0))
        config = Config(backend_port=first.getsockname()[1], frontend_port=second.getsockname()[1],
                        max_events=20, max_db_mib=8, startup_seconds=12)
    write_json(state / "config.json", asdict(config))
    (state / "venv").symlink_to(sys.prefix, target_is_directory=True)
    yield state, config
    assert loadtest._port_available(config.backend_port)


def test_loadtest_measures_reads_writes_probes_and_recovery(load_state):
    state, config = load_state
    result = loadtest.measure(state, config, [10], [1, 2], 10, 20, 1)
    assert result["configuration"]["max_events"] == 20
    assert result["versions"]["fastapi"]
    run = result["scale_runs"][0]
    assert run["events"] == 10 and run["repetition"] == 1
    assert run["ingest"]["status_counts"] == {"201": 10}
    assert run["ingest"]["unexpected_errors"] == 0
    assert {item["concurrency"] for item in run["reads"]} == {1, 2}
    for read in run["reads"]:
        assert read["status_counts"] == {"200": 20}
        assert read["unexpected_errors"] == 0
        assert read["latency_ms"]["p50"] <= read["latency_ms"]["p99"]
    assert run["duplicate"]["status_counts"] == {"200": 4}
    assert run["conflict"]["status_counts"] == {"409": 1}
    assert run["saturation"] == {"skipped": "capacity_available"}
    assert run["database"]["status"] == "ok" and run["database"]["events"] == 10
    assert run["recovery"]["healthy"] is True and run["recovery"]["process_alive"] is True
    assert len(result["write_runs"]) == 2
    for write in result["write_runs"]:
        assert write["write"]["status_counts"] == {"201": 10}
        assert write["write"]["unexpected_errors"] == 0
        assert write["database"]["events"] == 10
        assert write["recovery"]["healthy"] is True


def test_loadtest_reports_capacity_saturation(load_state):
    state, config = load_state
    result = loadtest.measure(state, config, [20], [1], 10, 10, 1)
    run = result["scale_runs"][0]
    assert run["ingest"]["status_counts"] == {"201": 20}, run["ingest"]
    assert run["database"]["events"] == 20
    assert run["saturation"]["status_counts"] == {"507": 1}, run["saturation"]
    assert run["saturation"]["unexpected_errors"] == 0


@pytest.mark.parametrize("missing", [0, 19])
def test_incomplete_ingest_does_not_run_mutating_probes(load_state, monkeypatch, missing):
    state, config = load_state
    call = loadtest._Session.call
    rejected = False

    def reject_one(session, path, *, method="GET", body=None, token=None):
        nonlocal rejected
        if method == "POST" and not rejected:
            event = json.loads(body)
            if (
                event["session_id"].startswith("synthetic-load-")
                and event["extensions"]["sanvic.synthetic"]["sequence"] == missing
            ):
                rejected = True
                return 503, b""
        return call(session, path, method=method, body=body, token=token)

    monkeypatch.setattr(loadtest._Session, "call", reject_one)
    result = loadtest.measure(state, config, [20], [1], 10, 10, 1)
    run = result["scale_runs"][0]
    assert run["ingest"]["status_counts"] == {"201": 19, "503": 1}
    assert run["ingest"]["unexpected_errors"] == 1
    assert run["database"]["events"] == 19
    for probe in ("duplicate", "conflict", "saturation"):
        assert run[probe] == {"skipped": "ingest_incomplete"}
    assert run["reads"][0]["status_counts"] == {"200": 10}
    assert run["recovery"]["healthy"] is True


def test_loadtest_parses_ps_cpu_time_and_percentiles():
    assert loadtest._cpu_seconds("0:04.17") == 4.17
    assert loadtest._cpu_seconds("01:02:03") == 3723.0
    assert loadtest._cpu_seconds("1-00:00:01") == 86401.0
    assert loadtest._cpu_seconds(None) is None
    assert loadtest._cpu_seconds("invalid") is None
    assert loadtest._percentile([], 0.95) is None
    assert loadtest._percentile([5.0, 1.0, 3.0], 0.5) == 3.0
    assert loadtest._percentile([1.0, 2.0], 0.99) == 2.0


def test_worker_closes_failed_connection_without_retrying_operation(monkeypatch):
    observed = []

    class Session:
        def __init__(self, port):
            self.closed = False

        def close(self):
            self.closed = True

    def operation(session, index):
        observed.append(index)
        if index == 0:
            raise TimeoutError
        assert session.closed
        return 200, b""

    monkeypatch.setattr(loadtest, "_Session", Session)
    records, wall = loadtest._concurrent(2, 1, operation, port=18000)
    phase = loadtest._phase("read", records, wall, 1, expected={200})
    assert observed == [0, 1]
    assert phase["status_counts"] == {"200": 1, "transport": 1}
    assert phase["unexpected_errors"] == 1


def test_loadtest_handles_empty_database_and_rejects_unsafe_limits(load_state):
    state, config = load_state
    result = loadtest.measure(state, config, [0], [1], 5, 5, 1)
    run = result["scale_runs"][0]
    assert run["ingest"]["requests"] == 0
    assert run["duplicate"] == {"skipped": "empty_database"}
    assert run["database"]["events"] == 0
    assert run["recovery"]["healthy"] is True
    for kwargs in (
        {"counts": [21], "concurrencies": [1], "write_events": 5, "read_requests": 5, "repetitions": 1},
        {"counts": [1], "concurrencies": [0], "write_events": 5, "read_requests": 5, "repetitions": 1},
        {"counts": [1], "concurrencies": [1], "write_events": 5, "read_requests": 5, "repetitions": 0},
        {"counts": [1], "concurrencies": [1], "write_events": 1, "read_requests": 5, "repetitions": 4},
    ):
        with pytest.raises(OperationError):
            loadtest.measure(state, config, **kwargs)
