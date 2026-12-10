from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import asdict, replace
import os
import signal
import socket
import subprocess
import sys
from threading import Thread
import time
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(sys.platform not in ("darwin", "linux"), reason="POSIX supervisor")
pytest.importorskip("fastapi")

from sanvic.local_ops import config as config_module
from sanvic.local_ops import install, services
from sanvic.local_ops.config import Config, OperationError, load_config, lock, private_directory, read_json, write_json


@pytest.mark.parametrize("changes", [
    {"backend_port": 80}, {"frontend_port": True}, {"backend_port": Config.frontend_port},
    {"database": "../foreign.sqlite3"}, {"environment": "production"}, {"max_events": 0},
    {"max_db_mib": 1025}, {"retention_seconds": False}, {"sweep_seconds": 3601},
    {"startup_seconds": 0}, {"restart_attempts": 4}, {"log_level": "debug"},
    {"watchdog": 1}, {"health_interval_seconds": 0}, {"health_failures": 11},
    {"health_grace_seconds": -1},
    {"backup_keep": 0}, {"backup_max_mib": 1025}, {"backup_max_age_days": 0},
])
def test_invalid_config(changes):
    with pytest.raises(OperationError):
        Config(**changes)


def test_config_has_safe_defaults_and_rejects_unknown_fields(tmp_path):
    path = private_directory(tmp_path / "instance")
    assert load_config(path, create=True) == Config()
    before = (path / "config.json").read_bytes()
    assert load_config(path, create=True) == Config()
    assert (path / "config.json").read_bytes() == before
    write_json(path / "config.json", {"token": "not-allowed"})
    with pytest.raises(OperationError, match="config.json inválido"):
        load_config(path)


def test_deeply_nested_config_reports_safe_error(tmp_path):
    state = private_directory(tmp_path / "instance")
    path = state / "config.json"
    path.touch(mode=0o600)
    path.write_bytes(b"[" * 20_000 + b"0" + b"]" * 20_000)
    with pytest.raises(OperationError, match="config.json inválido"):
        load_config(state)


def test_local_json_limit_counts_bytes_actually_read(tmp_path):
    state = private_directory(tmp_path / "instance")
    path = state / "metadata.json"
    path.touch(mode=0o600)
    exact_limit = b"{}" + b" " * (64 * 1024 - 2)
    path.write_bytes(exact_limit)
    assert read_json(path) == {}
    path.write_bytes(exact_limit + b" ")
    assert read_json(path) is None


def test_read_json_retries_inode_unlinked_by_atomic_replace(tmp_path, monkeypatch):
    path = private_directory(tmp_path / "instance") / "status.json"
    write_json(path, {"phase": "running"})
    real_fstat = os.fstat
    retired = []

    def fake_fstat(descriptor):
        info = real_fstat(descriptor)
        if not retired:
            retired.append(info.st_ino)
            fields = list(info)
            fields[3] = 0
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(config_module.os, "fstat", fake_fstat)
    assert read_json(path) == {"phase": "running"}
    assert retired


def test_read_json_does_not_follow_links(tmp_path):
    target = tmp_path / "target.json"
    write_json(target, {"phase": "running"})
    path = private_directory(tmp_path / "instance") / "status.json"
    path.symlink_to(target)
    with pytest.raises(OperationError, match="inseguro"):
        read_json(path)
    assert target.read_text()


def test_status_exhaustion_closes_descriptors_and_next_read_recovers(tmp_path, monkeypatch):
    state = private_directory(tmp_path / "instance")
    path = state / "status.json"
    write_json(path, {"phase": "starting"})
    opened, closed, delays = [], [], []
    real_fstat = os.fstat
    real_close = os.close

    def replace_before_fstat(descriptor):
        opened.append(descriptor)
        write_json(path, {"phase": "running"})
        info = real_fstat(descriptor)
        assert info.st_nlink == 0
        return info

    def close(descriptor):
        closed.append(descriptor)
        real_close(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(config_module.os, "fstat", replace_before_fstat)
        patch.setattr(config_module.os, "close", close)
        patch.setattr(config_module, "time", SimpleNamespace(sleep=delays.append))
        with pytest.raises(config_module.JsonSnapshotBusy, match="inestable"):
            services.status(state)
    assert len(opened) == 5
    assert closed == opened
    assert delays == [.001, .002, .004, .008]
    assert services.status(state) == {"phase": "running"}


@pytest.mark.parametrize("outcome", ["ready", "timeout", "unsafe"])
def test_start_handles_snapshot_contention_within_existing_deadline(tmp_path, monkeypatch, outcome):
    state = private_directory(tmp_path / "instance")
    config = Config(startup_seconds=2)
    clock = SimpleNamespace(now=0.0)
    stop_requests = []
    attempts = []
    generation = "test-generation"

    def status(_state):
        attempts.append(clock.now)
        if outcome == "unsafe":
            raise OperationError("Archivo de instancia inseguro: status.json.")
        if outcome == "ready" and len(attempts) == 2:
            return {"generation": generation, "phase": "running"}
        raise config_module.JsonSnapshotBusy("Archivo de instancia inestable: status.json.")

    monkeypatch.setattr(services, "running", lambda _: False)
    monkeypatch.setattr(services, "load_config", lambda _: config)
    monkeypatch.setattr(services, "commands", lambda *_: {})
    monkeypatch.setattr(services, "available_ports", lambda _: nullcontext())
    monkeypatch.setattr(services, "uuid4", lambda: SimpleNamespace(hex=generation))
    monkeypatch.setattr(services, "time", SimpleNamespace(
        monotonic=lambda: clock.now, sleep=lambda _: setattr(clock, "now", clock.now + 1),
    ))
    monkeypatch.setattr(services.subprocess, "Popen", lambda *a, **k: SimpleNamespace(poll=lambda: None))
    monkeypatch.setattr(services, "status", status)
    monkeypatch.setattr(services, "stop", lambda _: stop_requests.append(read_json(state / "stop.request")))

    if outcome == "ready":
        assert services.start(state)["phase"] == "running"
        assert attempts == [0, 1]
        assert stop_requests == []
    else:
        message = "plazo" if outcome == "timeout" else "inseguro"
        with pytest.raises(OperationError, match=message):
            services.start(state)
        assert attempts == list(range(10 if outcome == "timeout" else 1))
        assert stop_requests == [True]


def test_read_json_refuses_fifo_without_blocking(tmp_path):
    path = private_directory(tmp_path / "instance") / "status.json"
    os.mkfifo(path, 0o600)
    os.chmod(path, 0o600)
    with pytest.raises(OperationError, match="inseguro"):
        read_json(path)


def test_read_json_survives_concurrent_atomic_replacement(tmp_path):
    path = private_directory(tmp_path / "instance") / "status.json"
    write_json(path, {"n": 0})

    def writer():
        for value in range(400):
            write_json(path, {"n": value})

    with ThreadPoolExecutor(max_workers=1) as pool:
        writing = pool.submit(writer)
        for _ in range(1_000):
            snapshot = read_json(path)
            assert isinstance(snapshot, dict) and isinstance(snapshot.get("n"), int)
        writing.result()


@pytest.mark.parametrize("value", [None, [], "running"])
def test_status_rejects_non_object_snapshots(tmp_path, value):
    state = private_directory(tmp_path / "instance")
    assert services.status(state)["phase"] == "stopped"
    write_json(state / "status.json", value)
    with pytest.raises(OperationError, match="Estado de instancia inválido"):
        services.status(state)


def test_directory_and_file_symlinks_are_refused(tmp_path):
    state = private_directory(tmp_path / "instance")
    link = tmp_path / "link"
    link.symlink_to(state)
    with pytest.raises(OperationError):
        private_directory(link)
    db = tmp_path / "unmanaged.sqlite3"
    db.write_bytes(b"untouched")
    (state / Config.database).symlink_to(db)
    with pytest.raises(OperationError, match="inseguro"):
        services.database_path(state, Config())
    assert db.read_bytes() == b"untouched"


def test_install_steps_follow_both_locks_and_reuse_credentials(tmp_path, monkeypatch):
    state = private_directory(tmp_path / "instance")
    calls = []

    def step(argv, description, **options):
        calls.append(argv)
        if description == "la compilación del frontend":
            dist = options["cwd"] / "dist"
            dist.mkdir()
            (dist / "index.html").touch()
        if description == "la lectura de versiones Python":
            return '{"python":"3.12.0"}'
        return ""

    def provision(directory):
        calls.append(["provision"])
        write_json(directory / "access.json", "access-0123456789abcdef")

    monkeypatch.setattr(install, "tools", lambda: ("/test/node", "/test/npm", {"node": "test"}))
    monkeypatch.setattr(install, "_step", step)
    monkeypatch.setattr(install, "provision", provision)
    monkeypatch.setattr(install, "initialize_db", lambda *args: calls.append(["initialize"]))
    install.install(state, Config())
    install.install(state, Config())
    assert sum("--require-hashes" in argv and "--only-binary=:all:" in argv for argv in calls) == 2
    assert sum(argv[:2] == ["/test/npm", "ci"] and "--ignore-scripts" in argv for argv in calls) == 2
    assert calls.count(["provision"]) == 1
    assert calls.count(["initialize"]) == 2


FRONTEND_FIXTURE = '''
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import socketserver
import sys
import traceback

LOG = "frontend-fixture.log"

def record(message):
    with open(LOG, "a", encoding="utf-8") as stream:
        stream.write(message + "\\n")

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        record(f"request {self.path}")
        try:
            if self.path == "/":
                status, body = 200, b'<title>Sanvic</title><div id="root"></div>'
                record(f"root {status} {len(body)}")
            else:
                port = int(os.environ["SANVIC_BACKEND_PORT"])
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.request("GET", self.path)
                    response = conn.getresponse()
                    status, body = response.status, response.read()
                finally:
                    conn.close()
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            record(traceback.format_exc())
            raise

class Server(HTTPServer):
    def server_bind(self):
        # HTTPServer resolves the hostname here; reverse DNS can stall on shared CI runners.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port

port = int(sys.argv[sys.argv.index("--port") + 1])
record(f"start pid={os.getpid()} port={port} backend={os.environ.get('SANVIC_BACKEND_PORT')}")
print("secret-fixture-not-a-log", file=sys.stderr, flush=True)
server = Server(("127.0.0.1", port), Handler)
record("listening")
server.serve_forever()
'''


@pytest.fixture
def instance(tmp_path):
    state = private_directory(tmp_path / "instance")
    with socket.socket() as first, socket.socket() as second:
        for sock in (first, second):
            sock.bind(("127.0.0.1", 0))
        # Default startup budget: cold imports on shared runners can exceed a few seconds.
        config = Config(backend_port=first.getsockname()[1], frontend_port=second.getsockname()[1],
                        max_events=2, startup_seconds=12)
    write_json(state / "config.json", asdict(config))
    (state / "venv").symlink_to(sys.prefix, target_is_directory=True)
    dist = state / "frontend/dist"
    dist.mkdir(parents=True)
    (dist / "index.html").touch()
    script = state / "frontend/node_modules/vite/bin/vite.js"
    script.parent.mkdir(parents=True)
    script.write_text(FRONTEND_FIXTURE)
    write_json(state / "runtime.json", {"node_path": sys.executable, "versions": {"fixture": True}})
    previous_mask = os.umask(0o077)
    try:
        install.provision(state)
        install.initialize_db(state, config)
        yield state, config, script
    finally:
        try:
            services.stop(state)
        finally:
            os.umask(previous_mask)


def wait_for(predicate, state=None, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    detail = ""
    if state is not None:
        log = state / "frontend/frontend-fixture.log"
        detail = f" status={services.status(state)} fixture={log.read_text() if log.exists() else 'missing'}"
    pytest.fail("State transition did not complete" + detail)


def start_or_report(state):
    try:
        return services.start(state)
    except OperationError as error:
        log = state / "frontend/frontend-fixture.log"
        pytest.fail(f"{error} status={services.status(state)} "
                    f"fixture={log.read_text() if log.exists() else 'missing'}")


def test_start_stop_restart_and_persistent_limits(instance):
    state, config, _ = instance
    assert start_or_report(state)["phase"] == "running"
    with pytest.raises(OperationError, match="Ya hay"):
        services.start(state)
    with lock(state / "control.lock") as first:
        assert first is not None
        with lock(state / "control.lock") as second:
            assert second is None
    assert services.seed(state, config.backend_port, 2) == 2
    with pytest.raises(OperationError, match="HTTP 507"):
        services.seed(state, config.backend_port, 1)
    first = services.diagnose(state, config, detailed=True)
    assert first["database"]["status"] == "ok"
    assert all(service["http_healthy"] for service in first["services"].values())
    services.stop(state)
    assert services.status(state)["phase"] == "stopped"
    assert not services.healthy(config.backend_port)
    install.initialize_db(state, config)
    start_or_report(state)
    with pytest.raises(OperationError, match="HTTP 507"):
        services.seed(state, config.backend_port, 1)
    digest = services.token(state, "reader")
    published = (state / "status.json").read_text()
    assert digest not in published and "secret-fixture-not-a-log" not in published


def test_durable_admission_after_controller_exit_and_watchdog(instance):
    from concurrent.futures import ThreadPoolExecutor
    from dataclasses import replace
    from threading import Event

    from sanvic.alerts import decode_event
    from sanvic.backend.maintenance import Admission
    from sanvic.backend.storage import Repository
    from sanvic.synthetic_alerts import synthetic_events

    state, config, _ = instance
    config = replace(config, synthetic_maintenance=True, health_interval_seconds=1,
                     health_grace_seconds=0, health_failures=1, max_events=3)
    write_json(state / "config.json", asdict(config))
    gate = Admission(state / config.database)
    gate.initialize()

    def controller(action, *, expected=86):
        result = subprocess.run(
            [sys.executable, "-c",
             "import os,sys; from pathlib import Path; from sanvic.local_ops.__main__ import main; "
             "code=main(['--state-dir', sys.argv[1], 'maintenance', sys.argv[2]]); os._exit(code or 86)",
             str(state), action], capture_output=True, timeout=10,
        )
        assert result.returncode == expected, result.stderr

    for action in ("drain", "verify", "resume"):
        controller(action)
    initial = start_or_report(state)
    assert services.seed(state, config.backend_port, 1) == 1
    writing, release = Event(), Event()

    def clock():
        writing.set()
        assert release.wait(10)
        return time.time_ns()

    settings = replace(config.backend_settings(state / config.database, state / "unused"),
                       synthetic_maintenance=True)
    repository = Repository(settings, clock_ns=clock)
    payload = next(synthetic_events(1, session_id="synthetic-drain"))
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(repository.submit, decode_event(payload))
        try:
            assert writing.wait(5)
            controller("pause")
            controller("drain", expected=1)
        finally:
            release.set()
        accepted, created = pending.result(timeout=5)
        assert created
    old_backend = initial["services"]["backend"]

    def recovered():
        # A previous "running" state cannot be paired with the next restart count.
        snapshot = services.status(state)
        return (snapshot.get("phase") == "running" and snapshot.get("restart_count") == 1
                and snapshot.get("services", {}).get("backend") not in (None, old_backend))

    for phase in ("paused", "drained", "verified"):
        assert Admission(state / config.database).read()["phase"] == phase
        with pytest.raises(OperationError, match="HTTP 503"):
            services.seed(state, config.backend_port, 1)
        if phase == "paused":
            # Suspend only the fixture backend whose launch was just verified.
            os.kill(old_backend, signal.SIGSTOP)
            wait_for(recovered, state)
            with pytest.raises(OperationError, match="HTTP 503"):
                services.seed(state, config.backend_port, 1)
            code, _ = services.request(config.backend_port, f"/api/v1/alerts/{accepted.alert_id}",
                                       token=services.token(state, "reader"))
            assert code == 200
            controller("drain")
        elif phase == "drained":
            controller("verify")
    controller("resume")
    assert services.seed(state, config.backend_port, 1) == 1
    with pytest.raises(OperationError, match="HTTP 507"):
        services.seed(state, config.backend_port, 1)
    controller("pause")
    marker = gate.directory / "state.json"
    write_json(marker, {"phase": "open"})
    controller("resume", expected=1)
    with pytest.raises(OperationError, match="HTTP 503"):
        services.seed(state, config.backend_port, 1)


def test_durable_admission_failed_publication_and_schema_change(instance):
    from sanvic.backend.maintenance import Admission, MaintenanceError

    state, config, _ = instance
    db = state / config.database
    gate = Admission(db)
    gate.initialize()
    gate.advance("drain")
    gate.advance("verify")
    interrupted = subprocess.run(
        [sys.executable, "-c",
         "import os,signal,sys; from pathlib import Path; from sanvic.backend.maintenance import Admission; "
         "Path.replace=lambda *_: os.kill(os.getpid(),signal.SIGKILL); "
         "Admission(Path(sys.argv[1])).advance('resume')",
         str(db)], timeout=10,
    )
    assert interrupted.returncode == -signal.SIGKILL
    assert gate.read()["phase"] == "verified"
    with pytest.raises(MaintenanceError, match="writes_paused"), gate.write():
        pytest.fail("accepted after interrupted publication")
    write_json(gate.directory / "state.json", {**gate.read(), "ddl_sha256": "0" * 64})
    with pytest.raises(MaintenanceError, match="schema_changed"):
        gate.advance("resume")
    assert gate.read()["phase"] == "verified"


def test_durable_admission_reserves_missing_database_for_recovery(instance):
    from sanvic.backend.maintenance import Admission
    from sanvic.local_ops import backup

    state, config, _ = instance
    db = state / config.database
    copy = backup.create(state, config)
    Admission(db).initialize()
    db.rename(state / "preserved.sqlite3")

    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, copy["name"], target=db)
    assert error.value.code == "restore_target_in_maintenance"
    assert not db.exists()
    assert (state / "preserved.sqlite3").is_file()
    assert backup.restore(state, config, copy["name"], target=state.parent / "isolated.sqlite3")["valid"]


def test_occupied_port_and_stale_pid_never_signal_unmanaged_process(instance):
    state, config, _ = instance
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"]) as unrelated:
        try:
            write_json(state / "status.json", {"phase": "running", "services": {"backend": unrelated.pid}})
            services.stop(state)
            assert unrelated.poll() is None
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", config.frontend_port))
                sock.listen(1)
                with pytest.raises(OperationError, match="ocupado"):
                    services.start(state)
                assert unrelated.poll() is None
        finally:
            unrelated.terminate()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux parent-death signal")
def test_guard_death_releases_child_listener_on_linux():
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    script = (
        "import socket, sys, time; "
        "listener = socket.socket(); listener.bind(('127.0.0.1', int(sys.argv[1]))); "
        "listener.listen(); time.sleep(20)"
    )

    def listening():
        with socket.socket() as probe:
            probe.settimeout(.2)
            return probe.connect_ex(("127.0.0.1", port)) == 0

    with subprocess.Popen(
        [sys.executable, "-m", "sanvic.local_ops", "_guard", sys.executable, "-c", script, str(port)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ) as guard:
        wait_for(listening, timeout=5)
        guard.kill()  # Signal only the Popen that belongs to this test.
        guard.wait(timeout=5)
        wait_for(lambda: not listening(), timeout=3)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS conservative guardian loss")
def test_macos_reports_occupied_port_after_owned_guard_is_killed(instance, monkeypatch):
    state, config, script = instance
    script.write_text(
        "import os\nfrom threading import Timer\n"
        "timer = Timer(8, lambda: os._exit(0))\ntimer.daemon = True\ntimer.start()\n" + FRONTEND_FIXTURE
    )
    popen = subprocess.Popen
    owned = []

    def track(*args, **kwargs):
        process = popen(*args, **kwargs)
        if "_guard" in args[0]:
            owned.append(process)
        return process

    monkeypatch.setattr(services.subprocess, "Popen", track)
    supervisor = Thread(target=services.supervise, args=(state, "guard-loss-test"))
    supervisor.start()
    try:
        wait_for(lambda: services.status(state)["phase"] == "running", state)
        frontend_guard = owned[1]
        frontend_guard.kill()
        wait_for(lambda: services.status(state)["phase"] == "failed", state)
        assert services.status(state)["reason"] == "guard_lost_ports_occupied"
        assert services._frontend_ready(config.frontend_port)
    finally:
        services.stop(state)
        supervisor.join(timeout=10)
    def listener_gone():
        with socket.socket() as probe:
            probe.settimeout(.2)
            return probe.connect_ex(("127.0.0.1", config.frontend_port)) != 0

    wait_for(listener_gone, state)


def test_failed_start_cleans_up_peer_and_suppresses_raw_error(instance):
    state, config, script = instance
    script.write_text("raise RuntimeError('secret-fixture-not-a-log')")
    with pytest.raises(OperationError, match="Arranque fallido"):
        services.start(state)
    assert services.status(state)["phase"] == "failed"
    assert not services.running(state)
    assert not services.healthy(config.backend_port)
    assert "secret-fixture-not-a-log" not in (state / "status.json").read_text()


def test_exit_recovers_once_then_stops_pair(instance):
    state, config, _ = instance
    old = start_or_report(state)["services"]["backend"]
    os.kill(old, signal.SIGTERM)

    def recovered():
        snapshot = services.status(state)
        return snapshot.get("phase") == "running" and snapshot.get("restart_count") == 1

    wait_for(recovered)
    new = services.status(state)["services"]["backend"]
    assert old != new
    os.kill(new, signal.SIGTERM)
    wait_for(lambda: not services.running(state))
    snapshot = services.status(state)
    assert snapshot["phase"] == "failed" and snapshot["restart_count"] == 1
    assert not services.healthy(config.frontend_port, frontend=True)


def test_guards_stop_services_if_supervisor_dies(instance):
    state, config, _ = instance
    write_json(state / "config.json", asdict(replace(config, restart_attempts=0)))
    supervisor = subprocess.Popen(
        [sys.executable, "-m", "sanvic.local_ops", "--state-dir", str(state), "_supervise", "test-generation"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        wait_for(lambda: services.status(state)["phase"] == "running", state)
    finally:
        supervisor.kill()
        supervisor.wait(timeout=5)
    wait_for(lambda: not services.running(state))
    assert not services.healthy(config.backend_port)
    assert not services.healthy(config.frontend_port, frontend=True)


@pytest.mark.parametrize("role", ["backend", "frontend"])
def test_watchdog_restarts_a_live_but_unresponsive_service(instance, role):
    state, config, _ = instance
    config = replace(config, watchdog=True, health_interval_seconds=1, health_failures=2,
                     health_grace_seconds=0, restart_attempts=1)
    write_json(state / "config.json", asdict(config))
    old = start_or_report(state)["services"][role]
    os.kill(old, signal.SIGSTOP)
    def recovered():
        snapshot = services.status(state)
        return (snapshot.get("phase") == "running" and snapshot.get("restart_count") == 1
                and snapshot.get("services", {}).get(role) not in (None, old))

    wait_for(recovered, state, timeout=40)
    assert services.healthy(config.backend_port)
    assert services.healthy(config.frontend_port, frontend=True)
    assert services.diagnose(state, config, detailed=False)["watchdog"]["enabled"] is True
    codes = {event["code"] for event in services.status(state)["recent_events"]}
    assert {"watchdog_unhealthy", f"unresponsive_{role}", "ready"} <= codes


def test_watchdog_is_opt_out(instance):
    state, config, _ = instance
    config = replace(config, watchdog=False, health_interval_seconds=1, health_failures=1,
                     health_grace_seconds=0, restart_attempts=1)
    write_json(state / "config.json", asdict(config))
    database = state / config.database
    pid = start_or_report(state)["services"]["backend"]
    os.kill(pid, signal.SIGSTOP)
    try:
        time.sleep(3)
        snapshot = services.status(state)
        assert snapshot["phase"] == "running"
        assert snapshot["services"]["backend"] == pid
        assert snapshot["health_failures"] == 0
        assert database.read_bytes().startswith(b"SQLite format 3")
    finally:
        os.kill(pid, signal.SIGCONT)
    wait_for(lambda: services.healthy(config.backend_port), state)
    assert services.diagnose(state, config, detailed=False)["watchdog"] == {
        "enabled": False, "interval_seconds": 1, "consecutive_failures": 0,
    }


def test_watchdog_stops_after_the_restart_budget(instance):
    state, config, _ = instance
    config = replace(config, watchdog=True, health_interval_seconds=1, health_failures=1,
                     health_grace_seconds=0, restart_attempts=0)
    write_json(state / "config.json", asdict(config))
    pid = start_or_report(state)["services"]["backend"]
    os.kill(pid, signal.SIGSTOP)
    wait_for(lambda: services.status(state)["phase"] == "failed", state, timeout=30)
    wait_for(lambda: not services.running(state), state)
    snapshot = services.status(state)
    assert snapshot["reason"].startswith("unresponsive_")
    assert snapshot["restart_count"] == 0
    assert not services.healthy(config.backend_port)
    assert (state / config.database).read_bytes().startswith(b"SQLite format 3")
