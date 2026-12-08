"""Prepare and activate a checked local frontend build without rolling back SQLite."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys
import tempfile

from . import backup, install, services
from .config import Config, OperationError, database_path, load_config, lock, private_directory, write_json
from .frontend_release import DIGEST, FILE, RELEASES, VERSION, active_dist, selection

_MAX_ASSETS = 4096
_MAX_BYTES = 64 * 1024**2


def _file_bytes(path: Path, limit: int) -> bytes:
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise OperationError("Un archivo del artefacto no cumple el presupuesto.")
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise OperationError("Un archivo del artefacto no cumple el presupuesto.")
        return data


def _copy_assets(source: Path, target: Path | None, budget: int = _MAX_BYTES) -> tuple[str, int]:
    if source.is_symlink() or not source.is_dir():
        raise OperationError("El build debe ser un directorio real.")
    manifest = {}
    total = 0
    entries = 0
    for root, dirs, names in os.walk(source, followlinks=False):
        entries += len(dirs) + len(names)
        if entries > _MAX_ASSETS:
            raise OperationError("Hay demasiados archivos en el build.")
        for directory in dirs:
            if (Path(root) / directory).is_symlink():
                raise OperationError("El build no puede contener enlaces simbólicos.")
        for name in names:
            path = Path(root) / name
            relative = path.relative_to(source)
            data = _file_bytes(path, budget - total)
            total += len(data)
            manifest[relative.as_posix()] = sha256(data).hexdigest()
            if target is not None:
                output = target / relative
                output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with output.open("xb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
    if "index.html" not in manifest:
        raise OperationError("Falta index.html en el build.")
    return sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest(), total


def _compatibility(state: Path, config: Config) -> dict:
    runtime = services.installed_runtime(state)
    versions = runtime["versions"]
    path = database_path(state, config)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        schema = db.execute("PRAGMA user_version").fetchone()[0]
        app_id = db.execute("PRAGMA application_id").fetchone()[0]
    return {
        "backend": versions["sanvic-edge"], "node": versions["node"], "vite": versions["vite"],
        "sqlite_schema": schema, "sqlite_application_id": app_id,
        "npm_lock_sha256": sha256(_file_bytes(state / "frontend/package-lock.json", 4 * 1024**2)).hexdigest(),
    }


def prepare(state: Path, config: Config, dist: Path, artifact: Path, version: str) -> str:
    if not VERSION.fullmatch(version):
        raise OperationError("La versión debe tener formato mayor.menor.parche.")
    if artifact.resolve().is_relative_to(dist.resolve()):
        raise OperationError("El artefacto se debe preparar fuera del build de origen.")
    artifact.mkdir(mode=0o700)
    compatibility = _compatibility(state, config)
    digest, size = _copy_assets(dist, artifact / "dist")
    write_json(artifact / "manifest.json", {"format": 1, "version": version, "compatibility": compatibility,
                                          "assets_sha256": digest, "size_bytes": size})
    return sha256(_file_bytes(artifact / "manifest.json", 65_536)).hexdigest()


def _stage(state: Path, config: Config, artifact: Path, trusted_manifest: str) -> dict:
    if artifact.is_symlink() or not artifact.is_dir() or not DIGEST.fullmatch(trusted_manifest):
        raise OperationError("Artefacto local o SHA-256 esperado inválido.")
    manifest = _file_bytes(artifact / "manifest.json", 65_536)
    if sha256(manifest).hexdigest() != trusted_manifest:
        raise OperationError("La huella del manifiesto no coincide.")
    data = json.loads(manifest)
    compatibility = _compatibility(state, config)
    if (not isinstance(data, dict) or type(data.get("format")) is not int or data["format"] != 1
            or not isinstance(data.get("version"), str) or not VERSION.fullmatch(data["version"])
            or not isinstance(data.get("assets_sha256"), str) or not DIGEST.fullmatch(data["assets_sha256"])
            or type(data.get("size_bytes")) is not int or not 1 <= data["size_bytes"] <= _MAX_BYTES
            or data.get("compatibility") != compatibility):
        raise OperationError("El artefacto no es compatible con el runtime y SQLite instalados.")
    source_bytes = database_path(state, config).stat().st_size
    if shutil.disk_usage(state).free < data["size_bytes"] + source_bytes + 2 * 1024**2:
        raise OperationError("Espacio insuficiente para preparar el build y la copia.")
    install._step([str(state / "venv/bin/python"), "-m", "pip", "check"], "la verificación de dependencias",
                  capture=True)
    releases = private_directory(state / RELEASES)
    destination = releases / trusted_manifest
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=releases) as directory:
        stage = Path(directory) / "dist"
        actual = _copy_assets(artifact / "dist", stage, data["size_bytes"])
        if actual != (data["assets_sha256"], data["size_bytes"]):
            raise OperationError("El contenido del build no coincide con su manifiesto.")
        if destination.exists() or destination.is_symlink():
            if _copy_assets(destination, None, data["size_bytes"]) != actual:
                raise OperationError("La versión preparada está dañada.")
        else:
            stage.rename(destination)
    return {"version": data["version"], "sha256": trusted_manifest, "compatibility": compatibility,
            "index_sha256": sha256(_file_bytes(destination / "index.html", 256 * 1024)).hexdigest()}


def _record(state: Path, current: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=".update-", dir=state,
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(current, stream, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(state / FILE)
        finally:
            temporary.unlink(missing_ok=True)
    fd = os.open(state, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _version(entry: dict | None, base: str) -> str:
    return base if entry is None else entry["version"]


def _complete(state: Path, current: dict, outcome: str) -> dict:
    pending = current["pending"]
    result = {"outcome": outcome, "from_version": pending["from_version"], "to_version": pending["to_version"]}
    current["entries"] = [*current["entries"][-19:], result]
    current["pending"] = None
    _record(state, current)
    return result


def recover(state: Path, current: dict, outcome: str = "interrupted") -> dict:
    pending = current["pending"]
    if (not isinstance(pending, dict) or not {"original", "previous", "from_version", "to_version"} <= pending.keys()
            or type(pending.get("was_running")) is not bool):
        raise OperationError("No hay una actualización recuperable.")
    services.stop(state)
    current["active"] = pending["original"]
    current["previous"] = pending["previous"]
    _record(state, current)
    if pending["was_running"]:
        services.start(state)
    return _complete(state, current, outcome)


def _activate(state: Path, config: Config, current: dict, target: dict | None, outcome: str) -> dict:
    base = services.installed_runtime(state)["versions"]["sanvic-edge"]
    if current["active"] == target:
        raise OperationError("La versión solicitada ya está activa.")
    if target is not None and target.get("compatibility") != _compatibility(state, config):
        raise OperationError("La versión solicitada requiere otro runtime o esquema.")
    running = services.running(state)
    saved = backup.create(state, config, label="before-frontend-update")
    backup.verify(state, saved["name"])
    current["pending"] = {
        "original": current["active"], "previous": current["previous"], "was_running": running,
        "from_version": _version(current["active"], base), "to_version": _version(target, base),
    }
    _record(state, current)
    try:
        services.stop(state)
        current["previous"], current["active"] = current["active"], target
        _record(state, current)
        services.start(state)
        dist = active_dist(state) or state / "frontend/dist"
        expected = sha256(_file_bytes(dist / "index.html", 256 * 1024)).hexdigest()
        code, body = services.request(config.frontend_port, "/", timeout=2)
        if (code != 200 or sha256(body).hexdigest() != expected
                or (target is not None and target.get("index_sha256") != expected)
                or not services.healthy(config.frontend_port, frontend=True)):
            raise OperationError("La comprobación de la versión activada falló.")
        if not running:
            services.stop(state)
    except BaseException:
        recover(state, current, "rolled_back")
        raise
    return _complete(state, current, outcome)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    action = actions.add_parser("prepare")
    action.add_argument("--dist", required=True, type=Path)
    action.add_argument("--artifact", required=True, type=Path)
    action.add_argument("--version", required=True)
    action = actions.add_parser("activate")
    action.add_argument("--artifact", required=True, type=Path)
    action.add_argument("--manifest-sha256", required=True)
    for name in ("recover", "rollback", "status"):
        actions.add_parser(name)
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        path = args.state_dir.expanduser()
        if not path.is_dir():
            raise OperationError("Usa una instalación existente.")
        state = private_directory(path)
        with lock(state / "control.lock") as lease:
            if lease is None:
                raise OperationError("Otra operación está en curso.")
            current = selection(state)
            config = load_config(state)
            if args.action == "status":
                base = services.installed_runtime(state)["versions"]["sanvic-edge"]
                result = {"version": _version(current["active"], base), "pending": current["pending"] is not None}
            elif args.action == "recover":
                result = recover(state, current)
            elif current["pending"] is not None:
                raise OperationError("Hay una actualización interrumpida; ejecuta recover.")
            elif args.action == "prepare":
                result = {"manifest_sha256": prepare(state, config, args.dist, args.artifact, args.version)}
            elif args.action == "activate":
                try:
                    target = _stage(state, config, args.artifact, args.manifest_sha256)
                except (OperationError, OSError, sqlite3.Error, ValueError, KeyError, TypeError):
                    base = services.installed_runtime(state)["versions"]["sanvic-edge"]
                    current["entries"] = [*current["entries"][-19:], {
                        "outcome": "rejected", "from_version": _version(current["active"], base), "to_version": None,
                    }]
                    _record(state, current)
                    raise
                result = _activate(state, config, current, target, "activated")
            else:
                result = _activate(state, config, current, current["previous"], "rolled_back")
        print(json.dumps(result, sort_keys=True))
    except OperationError as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, KeyboardInterrupt):
        print("No se pudo completar; consulta status y, si está pendiente, recover.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
