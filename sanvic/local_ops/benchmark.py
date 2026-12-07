"""Sequential measurements against the existing API, using disposable databases."""

from dataclasses import asdict, replace
import http.client
from math import ceil
from pathlib import Path
import platform
from statistics import median
from tempfile import TemporaryDirectory
import time

from . import install, services
from .config import Config, OperationError, write_json


def _latency(port: int, path: str, samples: int, credential=None) -> dict:
    values = []
    for _ in range(samples):
        start = time.perf_counter()
        try:
            response, _ = services.request(port, path, token=credential, timeout=5)
        except (OSError, http.client.HTTPException):
            raise OperationError("La petición de referencia no completó la medición.") from None
        if response != 200:
            raise OperationError(f"La petición de referencia devolvió HTTP {response}.")
        values.append((time.perf_counter() - start) * 1000)
    return {"samples": samples, "p50_ms": round(median(values), 3),
            "p95_ms": round(sorted(values)[ceil(samples * 0.95) - 1], 3)}


def measure(state: Path, config: Config, counts: list[int], repetitions: int, samples: int) -> dict:
    if (not 1 <= repetitions <= 5 or not 1 <= samples <= 100 or not 1 <= len(counts) <= 5
            or any(not 0 <= count <= min(config.max_events, 1000) for count in counts)):
        raise OperationError("Usa hasta cinco cargas dentro de 0–1.000 y max_events; 1–5 repeticiones y 1–100 muestras.")
    runtime = services.installed_runtime(state)
    runs = []
    config = replace(config, restart_attempts=0)
    with services.available_ports(config):
        pass
    for repetition in range(repetitions):
        # Alternate scenario order to reduce systematic warm-cache bias.
        for count in counts if repetition % 2 == 0 else reversed(counts):
            with TemporaryDirectory(prefix="measurement-", dir=state) as directory:
                instance = Path(directory)
                for resource in ("venv", "frontend"):
                    (instance / resource).symlink_to(state / resource, target_is_directory=True)
                write_json(instance / "config.json", asdict(config))
                write_json(instance / "runtime.json", runtime)
                install.provision(instance)
                install.initialize_db(instance, config)
                try:
                    start_time = time.perf_counter()
                    services.start(instance)
                    startup = time.perf_counter() - start_time
                    if count:
                        services.seed(instance, config.backend_port, count)
                    latency = {
                        "backend_health": _latency(config.backend_port, services.HEALTH, samples),
                        "frontend_proxy_alerts": _latency(
                            config.frontend_port, "/api/v1/alerts?limit=25", samples, services.token(instance, "reader"),
                        ),
                    }
                    snapshot = services.diagnose(instance, config, detailed=True)
                    runs.append({
                        "events": count, "repetition": repetition + 1,
                        "startup_seconds": round(startup, 3), "latency": latency,
                        "sqlite": snapshot["database"],
                        "resources_after_requests": {name: info["resources"]
                                                     for name, info in snapshot["services"].items()},
                        "management_after_requests": snapshot["management"],
                    })
                finally:
                    services.stop(instance)
    return {"system": platform.platform(), "architecture": platform.machine(), "versions": runtime["versions"],
            "configuration": asdict(config), "runs": runs}
