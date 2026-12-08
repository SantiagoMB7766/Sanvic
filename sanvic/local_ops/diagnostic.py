"""Export an allow-listed technical report for a synthetic local instance."""

import argparse
from collections import Counter
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

from . import backup, services
from .config import Config, OperationError, load_config, lock, read_json

_PHASES = {"starting", "running", "recovering", "failed", "stopped", "interrupted"}
_DATABASE_STATES = {"missing", "unavailable", "ok", "integrity_error"}
_EVENT_CODES = {
    "starting", "ready", "stopped", "service_exited", "startup_failed", "invalid_runtime_or_port",
    "backend_exited", "frontend_exited", "backend_exited_during_startup", "frontend_exited_during_startup",
    "backend_spawn_failed", "frontend_spawn_failed",
    "startup_not_ready_backend", "startup_not_ready_frontend", "startup_not_ready_backendfrontend",
    "startup_not_ready_unknown", "watchdog_unhealthy", "watchdog_recovered",
    "unresponsive_backend", "unresponsive_frontend", "unresponsive_pair",
    "guard_exited_by_signal", "guard_lost_ports_occupied",
}
_RUNTIME_VERSIONS = ("sanvic-edge", "python", "sqlite", "fastapi", "uvicorn", "node", "npm", "vite")
_PYTHON_PACKAGES = ("sanvic-edge", "fastapi", "uvicorn", "pydantic", "numpy", "opencv-python")
_VERSION = re.compile(r"[0-9]{1,5}(?:\.[0-9]{1,6}){1,4}(?:(?:a|b|rc|\.post|\.dev)[0-9]{1,6})?")


def _choice(value: object, allowed: set[str]) -> str | None:
    return value if isinstance(value, str) and value in allowed else None


def _version(value: object) -> str | None:
    return value if isinstance(value, str) and _VERSION.fullmatch(value) else None


def _number(value: object) -> float | int | None:
    if type(value) is int and 0 <= value <= 2**64 - 1:
        return value
    if type(value) is float and math.isfinite(value) and 0 <= value <= 2**64 - 1:
        return value
    return None


def _resources(values: dict | None) -> dict:
    values = values or {}
    return {key: _number(values.get(key)) for key in ("rss_kib", "cpu_percent_ps")}


def _physical_memory() -> int | None:
    try:
        if sys.platform == "darwin":
            value = subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "hw.memsize"], text=True, timeout=1, stderr=subprocess.DEVNULL,
            )
            return int(value)
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _updates(state: Path) -> dict:
    # This file is optional until the updater is implemented. No raw fields are copied.
    try:
        history = read_json(state / "update-history.json")
    except FileNotFoundError:
        return {"status": "not_available", "entries": []}
    except (OperationError, OSError, ValueError):
        return {"status": "unavailable", "entries": []}
    if not isinstance(history, dict) or history.get("format") != 1 or not isinstance(history.get("entries"), list):
        return {"status": "unavailable", "entries": []}
    entries = []
    for row in history["entries"][-20:]:
        if isinstance(row, dict):
            outcome = _choice(row.get("outcome"), {"activated", "rolled_back", "rejected", "interrupted"})
            if outcome:
                entries.append({"outcome": outcome, "from_version": _version(row.get("from_version")),
                                "to_version": _version(row.get("to_version"))})
    return {"status": "recorded", "entries": entries}


def collect(state: Path, config: Config) -> dict:
    """Project diagnostic observations into a fixed schema without private identifiers."""
    snapshot = services.diagnose(state, config, detailed=True)
    runtime = snapshot.get("versions")
    runtime = runtime if isinstance(runtime, dict) else {}
    installed = {}
    for name in _PYTHON_PACKAGES:
        try:
            installed[name] = _version(version(name))
        except PackageNotFoundError:
            installed[name] = None
    errors: Counter[str] = Counter()
    for item in snapshot["recent_events"][-20:]:
        if isinstance(item, dict) and item.get("level") == "warning":
            code = _choice(item.get("code"), _EVENT_CODES)
            if code:
                errors[code] += 1
    try:
        copies = backup.list_backups(state)
        metadata_ok = sum(item.get("valid") is True for item in copies)
        backups = {"status": "metadata_only", "metadata_ok": metadata_ok, "invalid": len(copies) - metadata_ok}
    except (OperationError, OSError, ValueError):
        backups = {"status": "unavailable", "metadata_ok": None, "invalid": None}
    disk = shutil.disk_usage(state)
    watchdog = snapshot.get("watchdog", {})
    return {
        "format": 1,
        "system": {
            "os": _choice(platform.system(), {"Darwin", "Linux"}),
            "os_version": _version(platform.mac_ver()[0] if sys.platform == "darwin" else platform.release().split("-")[0]),
            "architecture": _choice(platform.machine(), {"arm64", "aarch64", "x86_64", "AMD64"}),
            "logical_cpus": os.cpu_count(),
            "physical_ram_bytes": _number(_physical_memory()),
            "filesystem_total_bytes": disk.total,
            "filesystem_free_bytes": disk.free,
        },
        "report_python_packages": installed,
        "installed_runtime": {name: _version(runtime.get(name)) for name in _RUNTIME_VERSIONS},
        "phase": _choice(snapshot.get("phase"), _PHASES),
        "restart_count": _number(snapshot.get("restart_count")),
        "watchdog": {
            "enabled": watchdog.get("enabled") is True,
            "interval_seconds": _number(watchdog.get("interval_seconds")),
            "consecutive_failures": _number(watchdog.get("consecutive_failures")),
        },
        "services": {
            role: {
                "http_healthy": snapshot["services"][role].get("http_healthy") is True,
                "resources": _resources(snapshot["services"][role].get("resources")),
            } for role in ("backend", "frontend")
        },
        "management": {
            role: _resources(snapshot.get("management", {}).get(role))
            for role in ("supervisor", "backend_guard", "frontend_guard")
        },
        "recent_technical_errors": dict(sorted(errors.items())),
        "sqlite": {
            "quick_check_status": _choice(snapshot["database"].get("status"), _DATABASE_STATES),
            "main_file_bytes": _number(snapshot["database"].get("bytes")),
            "diagnostic_library_version": _version(snapshot.get("sqlite_diagnostic_version")),
        },
        "backups": backups,
        "updates": _updates(state),
    }


def export(state: Path, destination: Path) -> None:
    """Publish a complete 0600 report without replacing any existing path."""
    with lock(state / "control.lock") as lease:
        if lease is None:
            raise OperationError("Hay otra operación para esta instancia.")
        report = collect(state, load_config(state))
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                     prefix=".sanvic-diagnostic-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.link(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        path = args.state_dir.expanduser()
        if path.is_symlink() or not path.is_dir() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
            raise OperationError("Se necesita un directorio de instancia existente y privado.")
        export(path.resolve(), args.output.expanduser())
    except (OSError, ValueError, TypeError, KeyError, OperationError):
        print("No se pudo exportar el informe; comprueba el estado y usa un archivo nuevo.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
