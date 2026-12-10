"""Loopback services owned by one supervisor and guarded by parent pipes."""

from contextlib import ExitStack, contextmanager
from dataclasses import replace
import http.client
import json
import os
from pathlib import Path
import select
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from uuid import uuid4

from .frontend_release import active_dist

from .config import (
    ROOT, Config, JsonSnapshotBusy, OperationError, access_path, check_private_file, database_path,
    load_config, lock, read_json, write_json,
)

LOOPBACK = "127.0.0.1"
HEALTH = "/api/v1/health"


def request(port: int, path: str, *, method="GET", body=None, token=None, timeout=1):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(LOOPBACK, port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read(256 * 1024)
    finally:
        conn.close()


def _frontend_ready(port: int) -> bool:
    status, body = request(port, "/")
    return status == 200 and b"Sanvic" in body and b'id="root"' in body


def healthy(port: int, *, frontend=False) -> bool:
    try:
        if frontend and not _frontend_ready(port):
            return False
        status, body = request(port, HEALTH)
        return status == 200 and json.loads(body) == {
            "schema_version": 1, "kind": "health", "status": "ok",
        }
    except (OSError, ValueError, http.client.HTTPException):
        return False


def _watchdog_failure(config: Config) -> str | None:
    if healthy(config.backend_port):
        return None if healthy(config.frontend_port, frontend=True) else "unresponsive_frontend"
    # The proxy depends on the backend. Probe just the console when the backend is down.
    try:
        if _frontend_ready(config.frontend_port):
            return "unresponsive_backend"
    except (OSError, http.client.HTTPException):
        pass
    return "unresponsive_pair"


def token(state: Path, role: str) -> str:
    value = read_json(access_path(state) / "tokens.json")
    if not isinstance(value, dict) or not isinstance(value.get(role), str):
        raise OperationError("Las credenciales locales son inválidas; usa renew con los servicios detenidos.")
    return value[role]


def seed(state: Path, port: int, count: int) -> int:
    from sanvic.synthetic_alerts import synthetic_events

    credential = token(state, "ingest")
    for index, event in enumerate(synthetic_events(
        count, session_id=f"synthetic-{uuid4().hex}", scenario_id="local-ops", uncertain_every=3,
    )):
        try:
            code, _ = request(port, "/api/v1/events", method="POST", body=event, token=credential, timeout=5)
        except (OSError, http.client.HTTPException):
            raise OperationError(f"Alta no confirmada; se admitieron {index} eventos anteriores.") from None
        if code != 201:
            raise OperationError(f"Alta rechazada (HTTP {code}); se admitieron {index} eventos anteriores.")
    return count


@contextmanager
def available_ports(config: Config):
    with ExitStack() as stack:
        for port in (config.backend_port, config.frontend_port):
            sock = stack.enter_context(socket.socket())
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((LOOPBACK, port))
                sock.listen(1)
            except OSError:
                raise OperationError(f"Puerto {port} ocupado o no disponible. Usa otro; no se detuvo ningún proceso.") from None
        yield


def runtime_env(config: Config) -> dict[str, str]:
    # Do not pass shells' credentials, proxies, debugger hooks or Node flags to the services.
    env = {key: os.environ[key] for key in ("HOME", "PATH", "TMPDIR", "LANG") if key in os.environ}
    return env | {
        "SANVIC_BACKEND_PORT": str(config.backend_port),
        "NODE_ENV": "production",
        "PYTHONNOUSERSITE": "1",
    }


def running(state: Path) -> bool:
    with lock(state / "services.lock") as lease:
        return lease is None


def stopped(state: Path) -> None:
    if running(state):
        raise OperationError("La instancia está activa; detén los servicios primero.")


def installed_runtime(state: Path) -> dict:
    try:
        runtime = read_json(state / "runtime.json")
    except FileNotFoundError:
        raise OperationError("Falta una instalación validada. Ejecuta install primero.") from None
    if (not isinstance(runtime, dict) or not isinstance(runtime.get("node_path"), str)
            or not Path(runtime["node_path"]).is_absolute()
            or not (state / "venv/bin/python").is_file()
            or not (state / "frontend/dist/index.html").is_file()):
        raise OperationError("Instalación incompleta. Repite install.")
    return runtime


def commands(state: Path, config: Config) -> dict[str, list[str]]:
    runtime = installed_runtime(state)
    db = database_path(state, config)
    credentials = access_path(state) / "credentials.json"
    check_private_file(credentials)
    dist = active_dist(state)
    preview_args = ["--outDir", str(dist)] if dist is not None else []
    marker = state / "maintenance"
    maintenance = config.synthetic_maintenance or marker.exists() or marker.is_symlink()
    return {
        "backend": [
            str(state / "venv/bin/python"), "-m", "sanvic.backend", "serve",
            "--credentials", str(credentials), "--db", str(db), "--port", str(config.backend_port),
            "--max-events", str(config.max_events), "--max-db-mib", str(config.max_db_mib),
            "--retention-seconds", str(config.retention_seconds), "--sweep-seconds", str(config.sweep_seconds),
            *(["--synthetic-maintenance"] if maintenance else []),
        ],
        "frontend": [
            runtime["node_path"], str(state / "frontend/node_modules/vite/bin/vite.js"), "preview",
            "--host", LOOPBACK, "--port", str(config.frontend_port), "--strictPort", *preview_args,
        ],
    }


def guard(argv: list[str]) -> int:
    """Own only a direct Popen child. EOF on stdin also stops it after supervisor death."""
    if sys.platform == "linux":
        child_entry = Path(__file__).with_name("_guard_linux.py")
        argv = [sys.executable, str(child_entry), str(os.getpid()), *argv]
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    try:
        print(child.pid, flush=True)
        while child.poll() is None:
            if select.select([sys.stdin], [], [], 0.1)[0]:
                break
        return child.returncode or 0
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def supervise(state: Path, generation: str) -> int:
    with lock(state / "services.lock") as lease:
        if lease is None:
            return 1
        config = load_config(state)
        stop_file = state / "stop.request"
        prior = status(state).get("recent_events", [])
        events = prior[-20:] if isinstance(prior, list) else []
        pids: dict[str, int] = {}
        guards: dict[str, int] = {}
        started = time.monotonic()
        retries = 0
        health_failures = 0

        def publish(phase: str, code: str, *, error=False, record=True) -> None:
            if record and (error or config.log_level == "info"):
                events.append({"at_unix": time.time(), "level": "warning" if error else "info", "code": code})
                del events[:-20]
            write_json(state / "status.json", {
                "generation": generation, "phase": phase, "reason": code, "services": pids,
                "supervisor": os.getpid(), "guards": guards,
                "backend_port": config.backend_port, "frontend_port": config.frontend_port,
                "database": config.database,
                "since_monotonic": started, "restart_count": retries,
                "watchdog": config.watchdog, "health_failures": health_failures,
                "recent_events": events,
            })

        while not stop_file.exists():
            workers: dict[str, subprocess.Popen] = {}
            failure = None
            ready = False
            guard_lost = False
            role = "backend"
            try:
                publish("starting", "starting")
                service_commands = commands(state, config)
                with available_ports(config):
                    pass
                started = time.monotonic()
                deadline = started + config.startup_seconds
                for role, argv in service_commands.items():
                    # Inherit the lease until every guard has reaped its process.
                    worker = subprocess.Popen(
                        [str(state / "venv/bin/python"), "-m", "sanvic.local_ops", "_guard", *argv],
                        cwd=state / "frontend" if role == "frontend" else ROOT,
                        env=runtime_env(config), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, pass_fds=(lease,),
                    )
                    workers[role] = worker
                    guards[role] = worker.pid
                    output = worker.stdout
                    if output is None or not select.select([output], [], [], max(0, deadline - time.monotonic()))[0]:
                        raise TimeoutError
                    pids[role] = int(output.readline(32))
                    output.close()
                backend_ready = False
                frontend_ready = False
                while not stop_file.exists() and time.monotonic() < deadline:
                    exited = next((name for name, worker in workers.items() if worker.poll() is not None), None)
                    if exited:
                        failure = f"{exited}_exited_during_startup"
                        break
                    backend_ready = healthy(config.backend_port)
                    frontend_ready = healthy(config.frontend_port, frontend=True)
                    if backend_ready and frontend_ready:
                        ready = True
                        health_failures = 0
                        publish("running", "ready")
                        break
                    time.sleep(0.1)
                if ready:
                    # Periodic liveness checks catch a live child that stops answering HTTP.
                    ready_at = time.monotonic()
                    last_check = ready_at
                    health_failures = 0
                    while not stop_file.exists():
                        failed = next((name for name, worker in workers.items() if worker.poll() is not None), None)
                        if failed:
                            guard_lost = (workers[failed].returncode or 0) < 0
                            failure = "guard_exited_by_signal" if guard_lost else f"{failed}_exited"
                            break
                        moment = time.monotonic()
                        if (config.watchdog and moment - ready_at >= config.health_grace_seconds
                                and moment - last_check >= config.health_interval_seconds):
                            last_check = moment
                            health_failure = _watchdog_failure(config)
                            if health_failure is None:
                                if health_failures:
                                    health_failures = 0
                                    publish("running", "watchdog_recovered")
                            else:
                                health_failures += 1
                                publish("running", "watchdog_unhealthy", error=True,
                                        record=health_failures == 1)
                                if health_failures >= config.health_failures:
                                    failure = health_failure
                                    break
                        time.sleep(0.1)
                elif not stop_file.exists() and failure is None:
                    # Bounded codes identify the unhealthy side without logging raw output.
                    unhealthy = ("backend" if not backend_ready else "") + ("frontend" if not frontend_ready else "")
                    failure = f"startup_not_ready_{unhealthy or 'unknown'}"
            except OperationError:
                failure = "invalid_runtime_or_port"
            except (OSError, ValueError):
                failure = f"{role}_spawn_failed"
            finally:
                for worker in workers.values():
                    if worker.stdout and not worker.stdout.closed:
                        worker.stdout.close()
                    if worker.stdin is not None:
                        worker.stdin.close()
                for worker in workers.values():
                    worker.wait()
                pids.clear()
                guards.clear()

            if stop_file.exists():
                break
            if guard_lost and sys.platform != "linux":
                try:
                    with available_ports(config):
                        pass
                except OperationError:
                    # Ports prove occupation only, never ownership. Do not retry or signal.
                    publish("failed", "guard_lost_ports_occupied", error=True)
                    return 1
            if not ready or retries >= config.restart_attempts:
                publish("failed", failure or "startup_failed", error=True)
                return 1
            retries += 1
            publish("recovering", failure or "service_exited", error=True)
            # Exponential backoff with a hard cap; the restart budget still bounds attempts.
            time.sleep(min(30.0, 0.5 * 2 ** (retries - 1)))
        publish("stopped", "stopped")
        return 0


def status(state: Path) -> dict:
    try:
        snapshot = read_json(state / "status.json")
    except FileNotFoundError:
        return {"phase": "stopped", "recent_events": [], "services": {}}
    if not isinstance(snapshot, dict):
        raise OperationError("Estado de instancia inválido.")
    return snapshot


def start(state: Path) -> dict:
    if running(state):
        raise OperationError("Ya hay un supervisor para esta instancia. Usa status o restart.")
    config = load_config(state)
    commands(state, config)
    with available_ports(config):
        pass
    (state / "stop.request").unlink(missing_ok=True)
    generation = uuid4().hex
    process = subprocess.Popen(
        [sys.executable, "-m", "sanvic.local_ops", "--state-dir", str(state), "_supervise", generation],
        cwd=ROOT, env=runtime_env(config), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True,
    )
    deadline = time.monotonic() + config.startup_seconds + 8
    try:
        while time.monotonic() < deadline:
            try:
                snapshot = status(state)
            except JsonSnapshotBusy:
                # The writer is active; a busy read proves neither readiness
                # nor failure. Use the existing process and startup deadline.
                snapshot = {}
            if snapshot.get("generation") == generation and snapshot["phase"] == "running":
                return snapshot
            if process.poll() is not None:
                reason = snapshot["reason"] if snapshot.get("generation") == generation else "supervisor_failed"
                raise OperationError(f"Arranque fallido ({reason}). Consulta diagnose; comprueba instalación y puertos.")
            time.sleep(0.1)
        raise OperationError("El supervisor no completó el arranque en el plazo; se solicitó la parada.")
    except (KeyboardInterrupt, OperationError, OSError, ValueError):
        # Request stop even before a newly spawned supervisor acquires its lease.
        write_json(state / "stop.request", True)
        stop(state)
        raise


def stop(state: Path) -> None:
    if not running(state):
        return
    write_json(state / "stop.request", True)
    deadline = time.monotonic() + 8
    while running(state):
        if time.monotonic() >= deadline:
            raise OperationError("La parada sigue en curso; consulta status. No se enviaron señales a PID externos.")
        time.sleep(0.1)


def _process_stats(pid: int, parent: int | None = None) -> dict:
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "ppid=", "-o", "rss=", "-o", "pcpu=", "-o", "time="],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=2, check=True,
            env=os.environ | {"LC_ALL": "C"},
        )
        ppid, rss, cpu, cpu_time = result.stdout.split()
        if parent is not None and int(ppid) != parent:
            raise ValueError
        return {"rss_kib": int(rss), "cpu_percent_ps": float(cpu), "cpu_time_ps": cpu_time}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"rss_kib": None, "cpu_percent_ps": None, "cpu_time_ps": None}


def diagnose(state: Path, config: Config, *, detailed: bool) -> dict:
    snapshot = status(state)
    active = running(state)
    ports = {name: snapshot.get(f"{name}_port", getattr(config, f"{name}_port"))
             for name in ("backend", "frontend")}
    services = {}
    for role, port in ports.items():
        pid = snapshot["services"].get(role) if active else None
        services[role] = {"port": port, "managed_pid": pid,
                          "http_healthy": healthy(port, frontend=role == "frontend") if pid else False}
        if detailed:
            services[role]["resources"] = _process_stats(pid, snapshot.get("guards", {}).get(role)) if pid else None
    phase = snapshot["phase"]
    if not active and phase in ("starting", "running", "recovering"):
        phase = "interrupted"
    result = {
        "phase": phase, "services": services, "restart_count": snapshot.get("restart_count", 0),
        "watchdog": {"enabled": config.watchdog, "interval_seconds": config.health_interval_seconds,
                     "consecutive_failures": snapshot.get("health_failures", 0)},
        "recent_events": snapshot["recent_events"],
        "uptime_seconds": round(time.monotonic() - snapshot["since_monotonic"], 2)
        if active and phase == "running" else None,
    }
    if detailed:
        live_config = replace(config, database=snapshot["database"]) if active and "database" in snapshot else config
        db = database_path(state, live_config)
        db_info: dict[str, str | int | None] = {"status": "missing", "bytes": None}
        if db.exists():
            db_info = {"status": "unavailable", "bytes": db.stat().st_size}
            try:
                connection = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)
                try:
                    result_check = connection.execute("PRAGMA quick_check(1)").fetchone()
                    db_info["status"] = "ok" if result_check == ("ok",) else "integrity_error"
                finally:
                    connection.close()
            except sqlite3.Error:
                pass
        try:
            runtime = read_json(state / "runtime.json")
        except FileNotFoundError:
            runtime = None
        versions = runtime.get("versions") if isinstance(runtime, dict) else None
        management = {}
        if active and snapshot.get("supervisor"):
            management["supervisor"] = _process_stats(snapshot["supervisor"])
            management.update({f"{name}_guard": _process_stats(pid, snapshot["supervisor"])
                               for name, pid in snapshot.get("guards", {}).items()})
        result.update(database=db_info, disk_free_bytes=shutil.disk_usage(state).free, management=management,
                      versions=versions, sqlite_diagnostic_version=sqlite3.sqlite_version)
    return result
