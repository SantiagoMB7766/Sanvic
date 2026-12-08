"""Reproducible local API load measurements on disposable synthetic databases."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from importlib.metadata import version
from math import ceil
import json
from pathlib import Path
import platform
import socket
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError, Lock
from time import perf_counter, sleep
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import http.client
from http.client import HTTPException

from sanvic.synthetic_alerts import synthetic_events

from . import install, services
from .config import ROOT, Config, OperationError, access_path, database_path, private_directory, write_json

_MAX_CONCURRENCY = 16
_MAX_REPETITIONS = 3
_MAX_REQUESTS = 5_000
_MAX_SCALE = 20_000


def _percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, max(0, ceil(len(ordered) * ratio) - 1))], 3)


def _cpu_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        days = 0
        if "-" in value:
            days_text, value = value.split("-", 1)
            days = int(days_text)
        parts = value.split(":")
        if len(parts) == 2:
            # macOS ps prints MM:SS.cc
            return days * 86_400 + int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return days * 86_400 + int(parts[0]) * 3_600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError:
        return None
    return None


def _usage(pid: int) -> dict:
    stats = services._process_stats(pid)
    return {"rss_kib": stats["rss_kib"], "cpu_seconds": _cpu_seconds(stats["cpu_time_ps"])}


def _delta(before: dict, after: dict) -> dict:
    start, end = before.get("cpu_seconds"), after.get("cpu_seconds")
    return {
        "rss_kib_after": after.get("rss_kib"),
        "cpu_seconds": round(end - start, 3) if start is not None and end is not None else None,
    }


def _database_info(path: Path) -> dict:
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            check = connection.execute("PRAGMA quick_check(1)").fetchone()
            events = connection.execute("SELECT count(*) FROM events").fetchone()[0]
            reviews = connection.execute("SELECT count(*) FROM reviews").fetchone()[0]
        finally:
            connection.close()
    except sqlite3.Error:
        return {"status": "unavailable", "bytes": path.stat().st_size if path.exists() else None}
    return {
        "status": "ok" if check == ("ok",) else "integrity_error",
        "bytes": path.stat().st_size,
        "events": events,
        "reviews": reviews,
    }


def _port_available(port: int) -> bool:
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((services.LOOPBACK, port))
            sock.listen(1)
        except OSError:
            return False
    return True


def _backend_command(instance: Path, config: Config) -> list[str]:
    credentials = access_path(instance) / "credentials.json"
    return [
        str(instance / "venv/bin/python"), "-m", "sanvic.backend", "serve",
        "--credentials", str(credentials), "--db", str(database_path(instance, config)),
        "--port", str(config.backend_port), "--max-events", str(config.max_events),
        "--max-db-mib", str(config.max_db_mib), "--retention-seconds", str(config.retention_seconds),
        "--sweep-seconds", str(config.sweep_seconds),
    ]


@contextmanager
def _backend(instance: Path, config: Config):
    if not (instance / "venv/bin/python").is_file():
        raise OperationError("Falta una instalación validada de la instancia.")
    if not _port_available(config.backend_port):
        raise OperationError(f"Puerto {config.backend_port} ocupado; no se detuvo ningún proceso.")
    process = subprocess.Popen(
        _backend_command(instance, config), cwd=ROOT, env=services.runtime_env(config),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        deadline = perf_counter() + config.startup_seconds + 8
        while perf_counter() < deadline:
            if process.poll() is not None:
                raise OperationError("El backend terminó durante el arranque del benchmark.")
            if services.healthy(config.backend_port):
                break
            sleep(0.05)
        else:
            raise OperationError("El backend no quedó disponible para el benchmark.")
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@contextmanager
def _disposable(state: Path, config: Config):
    with TemporaryDirectory(prefix="load-", dir=state) as directory:
        instance = Path(directory)
        (instance / "venv").symlink_to(state / "venv", target_is_directory=True)
        write_json(instance / "config.json", asdict(config))
        install.provision(instance)
        install.initialize_db(instance, config)
        yield instance


class _Session:
    """Keep one HTTP connection per worker so port churn is not part of the load."""

    def __init__(self, port: int, timeout: float = 10):
        self.connection = http.client.HTTPConnection(services.LOOPBACK, port, timeout=timeout)

    def call(self, path: str, *, method="GET", body=None, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        self.connection.request(method, path, body=body, headers=headers)
        response = self.connection.getresponse()
        body = response.read(256 * 1024 + 1)
        if len(body) > 256 * 1024:
            raise HTTPException("Response exceeds the benchmark limit")
        return response.status, body

    def close(self) -> None:
        self.connection.close()


def _concurrent(total: int, concurrency: int, operation, *, port: int,
                timeout: float = 30) -> tuple[list, float]:
    workers = min(concurrency, total)
    if workers <= 0:
        return [], 0.0
    barrier = Barrier(workers)
    results: list[tuple] = []
    lock = Lock()

    def worker(offset: int):
        local: list[tuple[int | None, float, str | None]] = []
        session = _Session(port)
        try:
            try:
                barrier.wait(timeout=timeout)
            except BrokenBarrierError:
                raise OperationError("La barrera de concurrencia no se sincronizó.") from None
            for index in range(offset, total, workers):
                started = perf_counter()
                try:
                    status, _ = operation(session, index)
                    local.append((status, (perf_counter() - started) * 1000, None))
                except (OSError, ValueError, HTTPException) as error:
                    local.append((None, (perf_counter() - started) * 1000, type(error).__name__))
                    # The next operation is independent; do not retry an uncertain write.
                    session.close()
        finally:
            session.close()
        with lock:
            results.extend(local)

    started = perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(worker, range(workers)))
    return results, perf_counter() - started


def _phase(name: str, records: list, wall: float, concurrency: int, *, expected: set[int]) -> dict:
    statuses = Counter("transport" if status is None else str(status) for status, _, _ in records)
    transport = Counter(error for status, _, error in records if status is None)
    latencies = [latency for _, latency, _ in records]
    expected_errors = {str(status) for status in expected if status >= 400}
    unexpected = sum(count for status, count in statuses.items()
                     if status == "transport" or (status.isdigit() and int(status) not in expected))
    return {
        "phase": name,
        "concurrency": min(concurrency, len(records)),
        "requests": len(records),
        "wall_seconds": round(wall, 3),
        "requests_per_second": round(len(records) / wall, 3) if wall > 0 else None,
        "latency_ms": {
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
            "p99": _percentile(latencies, 0.99),
            "max": round(max(latencies), 3) if latencies else None,
        },
        "status_counts": dict(sorted(statuses.items())),
        "transport_errors": dict(transport),
        "expected_error_statuses": sorted(expected_errors),
        "unexpected_errors": unexpected,
    }


def _payloads(count: int, *, session: str, uncertain_every: int = 3) -> list[bytes]:
    return list(synthetic_events(count, session_id=session, scenario_id="loadtest",
                                 uncertain_every=uncertain_every))


def _probe(port: int, credential: str, payload: bytes, *, expected: set[int], concurrency: int = 1) -> dict:
    records, wall = _concurrent(
        concurrency, concurrency,
        lambda session, _: session.call("/api/v1/events", method="POST", body=payload, token=credential),
        port=port,
    )
    return _phase("probe", records, wall, concurrency, expected=expected)


def _conflicting(payload: bytes) -> bytes:
    value = json.loads(payload)
    uncertainty = value.get("uncertainty", [])
    value["uncertainty"] = ["none_known"] if uncertainty != ["none_known"] else ["synthetic_uncertainty"]
    return json.dumps(value).encode("utf-8")


def _recovery(instance: Path, config: Config, process: subprocess.Popen, credential: str) -> dict:
    started = perf_counter()
    try:
        status, _ = services.request(config.backend_port, services.HEALTH, timeout=5)
        read_status, _ = services.request(config.backend_port, "/api/v1/alerts?limit=1",
                                          token=credential, timeout=5)
    except (OSError, ValueError, ConnectionError, HTTPException):
        return {"healthy": False, "requests": [], "process_alive": process.poll() is None}
    return {
        "healthy": status == 200 and read_status == 200,
        "requests": [{"path": services.HEALTH, "status": status},
                     {"path": "/api/v1/alerts?limit=1", "status": read_status}],
        "elapsed_ms": round((perf_counter() - started) * 1000, 3),
        "process_alive": process.poll() is None,
        "database": _database_info(database_path(instance, config)),
    }


def _validate(counts: list[int], concurrencies: list[int], write_events: int,
              read_requests: int, repetitions: int, config: Config) -> None:
    if (not counts or not concurrencies or not 1 <= len(counts) <= 5 or not 1 <= len(concurrencies) <= 5
            or any(type(count) is not int or not 0 <= count <= min(config.max_events, _MAX_SCALE) for count in counts)
            or any(type(level) is not int or not 1 <= level <= _MAX_CONCURRENCY for level in concurrencies)
            or type(write_events) is not int or not 1 <= write_events <= min(config.max_events, 2_000)
            or type(read_requests) is not int or not 1 <= read_requests <= _MAX_REQUESTS
            or type(repetitions) is not int or not 1 <= repetitions <= _MAX_REPETITIONS):
        raise OperationError(
            "Cargas: hasta 5 valores 0–20.000 y max_events; concurrencia 1–16; "
            "escrituras 1–2.000; lecturas 1–5.000; 1–3 repeticiones."
        )


def measure(state: Path, config: Config, counts: list[int], concurrencies: list[int],
            write_events: int, read_requests: int, repetitions: int) -> dict:
    _validate(counts, concurrencies, write_events, read_requests, repetitions, config)
    private_directory(state)
    concurrency_order = list(dict.fromkeys(concurrencies))
    scale_runs = []
    write_runs = []
    for repetition in range(1, repetitions + 1):
        order = counts if repetition % 2 else list(reversed(counts))
        levels = concurrency_order if repetition % 2 else list(reversed(concurrency_order))
        for count in order:
            with _disposable(state, config) as instance:
                payloads = _payloads(count, session=f"synthetic-load-{uuid4().hex}")
                with _backend(instance, config) as process:
                    before = _usage(process.pid)
                    ingest_before = before
                    ingest_token = services.token(instance, "ingest")
                    ingest_records, ingest_wall = _concurrent(
                        count, min(4, max(1, count)),
                        lambda session, index: session.call(
                            "/api/v1/events", method="POST", body=payloads[index], token=ingest_token
                        ),
                        port=config.backend_port,
                    )
                    ingest = _phase("ingest", ingest_records, ingest_wall, min(4, max(1, count)),
                                    expected={201})
                    ingest.update(_delta(ingest_before, _usage(process.pid)))
                    reads = []
                    reader_token = services.token(instance, "reader")
                    for level in levels:
                        read_before = _usage(process.pid)
                        records, wall = _concurrent(
                            read_requests, level,
                            lambda session, _: session.call("/api/v1/alerts?limit=25", token=reader_token),
                            port=config.backend_port,
                        )
                        phase = _phase("read", records, wall, level, expected={200})
                        phase.update(_delta(read_before, _usage(process.pid)))
                        reads.append(phase)
                    if not count:
                        duplicate = conflict = {"skipped": "empty_database"}
                        saturation = {"skipped": "capacity_available"}
                    elif ingest["status_counts"] != {"201": count}:
                        # A missing admission can turn a probe that should reject or replay
                        # into a new write. Preserve the observed database for diagnosis.
                        duplicate = conflict = saturation = {"skipped": "ingest_incomplete"}
                    else:
                        saturation = {"skipped": "capacity_available"}
                        duplicate = _probe(config.backend_port, ingest_token,
                                           payloads[0], expected={200}, concurrency=min(4, len(payloads)))
                        conflict = _probe(config.backend_port, ingest_token,
                                          _conflicting(payloads[0]), expected={409})
                        if count >= config.max_events:
                            overflow = _payloads(1, session=f"synthetic-overflow-{uuid4().hex}")[0]
                            saturation = _probe(config.backend_port, ingest_token, overflow, expected={507})
                    after = _usage(process.pid)
                    scale_runs.append({
                        "events": count,
                        "repetition": repetition,
                        "ingest": ingest,
                        "reads": reads,
                        "duplicate": duplicate,
                        "conflict": conflict,
                        "saturation": saturation,
                        "resources": _delta(before, after),
                        "database": _database_info(database_path(instance, config)),
                        "recovery": _recovery(instance, config, process, reader_token),
                    })
        for level in levels:
            with _disposable(state, config) as instance:
                payloads = _payloads(write_events, session=f"synthetic-write-{uuid4().hex}")
                with _backend(instance, config) as process:
                    before = _usage(process.pid)
                    write_token = services.token(instance, "ingest")
                    records, wall = _concurrent(
                        write_events, level,
                        lambda session, index: session.call(
                            "/api/v1/events", method="POST", body=payloads[index], token=write_token
                        ),
                        port=config.backend_port,
                    )
                    phase = _phase("concurrent_write", records, wall, level, expected={201})
                    phase.update(_delta(before, _usage(process.pid)))
                    write_runs.append({
                        "events": write_events,
                        "concurrency": level,
                        "repetition": repetition,
                        "write": phase,
                        "database": _database_info(database_path(instance, config)),
                        "recovery": _recovery(instance, config, process, services.token(instance, "reader")),
                    })
    return {
        "system": platform.platform(),
        "architecture": platform.machine(),
        "versions": {
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "fastapi": version("fastapi"),
            "uvicorn": version("uvicorn"),
            "sanvic-edge": version("sanvic-edge"),
        },
        "configuration": {
            "counts": counts,
            "concurrency": concurrency_order,
            "write_events": write_events,
            "read_requests": read_requests,
            "repetitions": repetitions,
            "max_events": config.max_events,
            "max_db_mib": config.max_db_mib,
            "retention_seconds": config.retention_seconds,
            "ingest_concurrency": min(4, max(1, max(counts) if counts else 1)),
        },
        "scale_runs": scale_runs,
        "write_runs": write_runs,
    }
