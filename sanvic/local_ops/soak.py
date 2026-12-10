"""Exercise a fresh synthetic instance and retain a bounded stability report."""

import argparse
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, replace
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from sanvic.backend.auth import Authenticator
from sanvic.object_dataset import new_output
from sanvic.synthetic_alerts import synthetic_events

from . import install, services
from .config import (
    Config, OperationError, ROOT, access_path, check_private_file, lock, private_directory, write_json,
)

_MAX_SECONDS = 86_400
_INTERVAL = 30
_WRITE_INTERVAL = 10
_LATENCY_LIMIT_MS = 10_000
_CREDENTIAL_SETUP_SECONDS = 900
_HTTP_TIMEOUT_SECONDS = 1


def _soak_time() -> float:
    # Python's monotonic clock can stop during suspend; the API checks expiry
    # against civil time even after the host resumes.
    if sys.platform == "darwin":
        return time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
    if hasattr(time, "CLOCK_BOOTTIME"):
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    return time.monotonic()


def _ports() -> tuple[int, int]:
    with socket.socket() as first, socket.socket() as second:
        for sock in (first, second):
            sock.bind((services.LOOPBACK, 0))
        return first.getsockname()[1], second.getsockname()[1]


def _bytes(state: Path) -> int:
    size = 0
    for path in state.iterdir():
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode):
            size += info.st_size
    return size


def _http(port: int, credential: str, payload: bytes | None, expiry: int) -> tuple[str, str, int]:
    start = time.monotonic()
    kind = "read" if payload is None else "write"
    # Re-check immediately before sending: a worker may start long after its
    # batch was admitted, for example across a host suspension.
    if time.time() + _HTTP_TIMEOUT_SECONDS >= expiry:
        return kind, "expired", 0
    try:
        if payload is None:
            status, _ = services.request(port, "/api/v1/alerts?limit=25", token=credential,
                                         timeout=_HTTP_TIMEOUT_SECONDS)
        else:
            status, _ = services.request(port, "/api/v1/events", method="POST",
                                         body=payload, token=credential, timeout=_HTTP_TIMEOUT_SECONDS)
        code = str(status)
    except (OSError, HTTPException, ValueError):
        code = "transport"
    return kind, code, math.ceil((time.monotonic() - start) * 1000)


def _percentiles(histogram: Counter) -> dict:
    samples = histogram.total()
    result = {}
    for label, fraction in (("p50", .50), ("p95", .95), ("p99", .99)):
        rank = math.ceil(samples * fraction)
        value = None
        for bucket, count in sorted(histogram.items()):
            rank -= count
            if rank <= 0:
                value = bucket if bucket <= _LATENCY_LIMIT_MS else None
                break
        result[label] = value
    return result


def _sample(state: Path, config: Config, start: float) -> dict:
    snapshot = services.diagnose(state, config, detailed=True)
    return {
        "elapsed_seconds": round(_soak_time() - start, 2),
        "phase": snapshot["phase"],
        "services": {role: {"resources": service["resources"], "http_healthy": service["http_healthy"]}
                     for role, service in snapshot["services"].items()},
        "management": snapshot["management"],
        "restart_count": snapshot["restart_count"],
        "sqlite": snapshot["database"],
        "state_file_bytes": _bytes(state),
        "disk_free_bytes": snapshot["disk_free_bytes"],
    }


def _exercise(state: Path, config: Config, child: subprocess.Popen, seconds: int,
              concurrency: int, profile: str, max_bytes: int, stop_requested: Callable[[], bool]) -> dict:
    credentials = {role: services.token(state, role) for role in ("reader", "ingest")}
    verifier_path = access_path(state) / "credentials.json"
    check_private_file(verifier_path)
    authenticator = Authenticator(verifier_path)
    verified = [authenticator.authenticate(token) for token in credentials.values()]
    expiry = min(entry.expires_at_s if entry is not None else 0 for entry in verified)
    reads: Counter[str] = Counter()
    writes: Counter[str] = Counter()
    latencies: dict[str, Counter[int]] = {"read": Counter(), "write": Counter()}
    start = _soak_time()
    samples = [_sample(state, config, start)]
    next_sample = start + _INTERVAL
    events = synthetic_events(math.ceil(seconds / _WRITE_INTERVAL), session_id="synthetic-soak")
    termination = "duration"
    skipped_ticks = 0
    omitted: Counter[str] = Counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        for tick in range(seconds):
            now = _soak_time()
            if now < start + tick:
                time.sleep(start + tick - now)
                now = _soak_time()
            if stop_requested():
                termination = "interrupted"
                break
            if now >= start + seconds:
                skipped_ticks += seconds - tick
                break
            if now >= start + tick + 1:
                skipped_ticks += 1
                continue
            if child.poll() is not None:
                termination = "supervisor_exited"
                break
            if _bytes(state) >= max_bytes or shutil.disk_usage(state).free < max_bytes:
                termination = "storage_limit"
                break
            # A filesystem check can also straddle a suspension.
            if _soak_time() >= start + tick + 1:
                skipped_ticks += 1
                continue
            if time.time() + _HTTP_TIMEOUT_SECONDS >= expiry:
                termination = "credentials_unavailable"
                break
            workers = concurrency if profile == "constant" or (tick // _INTERVAL) % 2 else 1
            tasks = []
            if tick % _WRITE_INTERVAL == 0:
                tasks.append(pool.submit(
                    _http, config.backend_port, credentials["ingest"], next(events), expiry,
                ))
                workers -= 1
            for _ in range(workers):
                tasks.append(pool.submit(_http, config.frontend_port, credentials["reader"], None, expiry))
            authentication_failed = False
            credentials_expired = False
            for task in tasks:
                kind, code, latency = task.result()
                if code == "expired":
                    omitted[kind] += 1
                    credentials_expired = True
                    continue
                (reads if kind == "read" else writes)[code] += 1
                latencies[kind][min(latency, _LATENCY_LIMIT_MS + 1)] += 1
                authentication_failed |= code == "401"
            # A server-side 401 is authoritative even if the same drained batch
            # also skipped operations after the local expiry precheck.
            if authentication_failed:
                termination = "authentication_failed"
                break
            if credentials_expired:
                termination = "credentials_unavailable"
                break
            now = _soak_time()
            if now >= next_sample:
                samples.append(_sample(state, config, start))
                next_sample = start + (int((now - start) // _INTERVAL) + 1) * _INTERVAL
    if termination == "duration":
        if not stop_requested():
            time.sleep(max(0, start + seconds - _soak_time()))
        if stop_requested():
            termination = "interrupted"
    samples.append(_sample(state, config, start))
    return {
        "termination": termination,
        "elapsed_seconds": samples[-1]["elapsed_seconds"],
        "skipped_ticks": skipped_ticks,
        "omitted_operations": dict(omitted),
        "http": {
            kind: {"status_counts": dict(counts), "latency_ms_upper_bound": _percentiles(latencies[kind]),
                   "samples_over_latency_limit": latencies[kind][_LATENCY_LIMIT_MS + 1]}
            for kind, counts in (("read", reads), ("write", writes))
        },
        "samples": samples,
    }


def _final_database(path: Path) -> dict:
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            integrity = (db.execute("PRAGMA integrity_check(1)").fetchone() == ("ok",)
                         and db.execute("PRAGMA foreign_key_check").fetchone() is None)
            events = db.execute("SELECT count(*) FROM events").fetchone()[0]
            return {"integrity_ok": integrity, "events": events}
    except sqlite3.Error:
        return {"integrity_ok": False, "events": None}


def measure(
    runtime: Path, state: Path, *, seconds: int, concurrency: int, profile: str,
    max_mib: int, stop_requested: Callable[[], bool] = lambda: False,
) -> dict:
    """Run on a caller-owned empty directory; never open the runtime's SQLite."""
    if not (1 <= seconds <= _MAX_SECONDS and 1 <= concurrency <= 8
            and profile in ("constant", "variable") and 4 <= max_mib <= 64):
        raise OperationError("Presupuesto inválido: 1–86.400 s, 1–8 trabajadores y 4–64 MiB.")
    if any(state.iterdir()):
        raise OperationError("La prueba requiere un directorio nuevo vacío.")
    settings = services.installed_runtime(runtime)
    max_bytes = max_mib * 1024**2
    if shutil.disk_usage(state).free < max_bytes:
        raise OperationError("Espacio insuficiente para la prueba.")
    backend, frontend = _ports()
    config = replace(Config(), backend_port=backend, frontend_port=frontend, health_interval_seconds=2,
                     health_grace_seconds=5, restart_attempts=3, max_db_mib=max_mib // 2)
    for name in ("venv", "frontend"):
        (state / name).symlink_to(runtime / name, target_is_directory=True)
    write_json(state / "runtime.json", settings)
    write_json(state / "config.json", asdict(config))
    # Provisioning precedes initialization and service startup. Include that time
    # in the lifetime of these disposable credentials, even at 24 hours.
    install.provision(state, lifetime_seconds=seconds + _CREDENTIAL_SETUP_SECONDS)
    install.initialize_db(state, config)
    generation = uuid4().hex
    with subprocess.Popen(
        [sys.executable, "-m", "sanvic.local_ops", "--state-dir", str(state), "_supervise", generation],
        cwd=ROOT, env=services.runtime_env(config), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True,
    ) as supervisor:
        try:
            deadline = time.monotonic() + config.startup_seconds + 8
            while time.monotonic() < deadline:
                if supervisor.poll() is not None:
                    raise OperationError("El supervisor sintético no arrancó.")
                if services.status(state).get("phase") == "running":
                    break
                time.sleep(.1)
            else:
                raise OperationError("El supervisor sintético no quedó listo a tiempo.")
            result = _exercise(state, config, supervisor, seconds, concurrency, profile, max_bytes, stop_requested)
        finally:
            snapshot = services.status(state)
            write_json(state / "stop.request", True)
            try:
                supervisor.wait(timeout=12)
            except subprocess.TimeoutExpired:
                supervisor.kill()
                supervisor.wait(timeout=3)
            services.stop(state)
    remaining = sum(
        services._process_stats(pid)["rss_kib"] is not None
        for pid in {*snapshot.get("guards", {}).values(), *snapshot.get("services", {}).values()}
    )
    try:
        with services.available_ports(config):
            ports_released = True
    except OperationError:
        ports_released = False
    result.update({
        "format": 1,
        "configuration": {"seconds": seconds, "concurrency": concurrency, "profile": profile, "max_mib": max_mib},
        "runtime_versions": settings.get("versions"),
        "final_database": _final_database(state / config.database),
        "cleanup": {"ports_released": ports_released, "suspected_remaining_processes": remaining},
    })
    return result


def main(argv: list[str] | None = None, *, stop_requested: Callable[[], bool] = lambda: False) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-state", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--profile", choices=["constant", "variable"], default="variable")
    parser.add_argument("--max-mib", type=int, default=24)
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        runtime = args.runtime_state.expanduser().resolve(strict=True)
        if not runtime.is_dir():
            raise OperationError("Se necesita un runtime existente.")
        private_directory(runtime)
        with lock(runtime / "control.lock") as lease:
            if lease is None or services.running(runtime):
                raise OperationError("Usa una instalación sintética detenida.")
            with new_output(args.output.expanduser()) as handle:
                state = Path(tempfile.mkdtemp(prefix="sanvic-soak-")).resolve()
                try:
                    result = measure(runtime, state, seconds=args.seconds, concurrency=args.concurrency,
                                     profile=args.profile, max_mib=args.max_mib, stop_requested=stop_requested)
                except BaseException:
                    print(f"Se conserva la instancia sintética para comprobar la parada: {state}", file=sys.stderr)
                    raise
                if result["cleanup"]["ports_released"] and not result["cleanup"]["suspected_remaining_processes"]:
                    shutil.rmtree(state)
                else:
                    print(f"Se conserva la instancia sintética para comprobar la parada: {state}", file=sys.stderr)
                json.dump(result, handle, indent=2, sort_keys=True, allow_nan=False)
                handle.write("\n")
        return 0 if (result["termination"] == "duration" and result["final_database"]["integrity_ok"]
                     and result["cleanup"]["ports_released"]
                     and not result["cleanup"]["suspected_remaining_processes"]) else 1
    except (OperationError, OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt):
        print("No se pudo completar el ensayo; comprueba instalación, permisos y presupuesto.", file=sys.stderr)
        return 1


def _run_cli() -> int:
    interrupted = False

    def request_stop(_signum: int, _frame: object) -> None:
        # Drain the current HTTP batch before cleanup and report publication.
        nonlocal interrupted
        interrupted = True

    signal.signal(signal.SIGINT, request_stop)
    return main(stop_requested=lambda: interrupted)


if __name__ == "__main__":
    sys.exit(_run_cli())
