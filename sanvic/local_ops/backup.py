"""Consistent SQLite backups and verified restores for synthetic instances."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
import time
from uuid import uuid4

from sanvic.backend.config import Settings
from sanvic.backend.storage import Repository, StorageError, _APPLICATION_ID, _MIGRATIONS

from .config import (
    Config, OperationError, access_path, check_private_file, database_path, lock, private_directory,
    read_json, write_json,
)

BACKUP_SUFFIX = ".sqlite3"
METADATA_SUFFIX = ".json"
BACKUP_DIRECTORY = "backups"
_FORMAT = 1
_NAME = re.compile(r"^backup-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}\.sqlite3$")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$")
_CHUNK = 1024 * 1024
_STALE_TEMP_SECONDS = 300
_SIDECARS = ("-journal", "-wal", "-shm")


class BackupError(OperationError):
    """A backup operation failed; the code is stable for tests and diagnostics."""

    _MESSAGES = {
        "invalid_backup_name": "Nombre de copia inválido.",
        "backup_corrupt": "La copia no es una base SQLite legible.",
        "backup_integrity_error": "La comprobación de integridad de la copia falló.",
        "backup_incompatible_schema": "La copia usa un esquema Sanvic incompatible.",
        "backup_missing": "Falta el archivo de copia o sus metadatos.",
        "backup_missing_metadata": "Faltan los metadatos de la copia.",
        "backup_invalid_metadata": "Los metadatos de la copia son inválidos.",
        "backup_metadata_mismatch": "Los metadatos no coinciden con la copia.",
        "backup_size_mismatch": "El tamaño de la copia no coincide con sus metadatos.",
        "backup_hash_mismatch": "El SHA-256 de la copia no coincide; puede estar corrupta.",
        "backup_quota_exceeded": "La copia no cabe en la cuota configurada.",
        "source_database_missing": "No existe la base SQLite de la instancia.",
        "source_exceeds_backup_quota": "La base supera la cuota máxima de copias.",
        "invalid_backup_label": "Etiqueta de copia inválida.",
        "backup_failed": "No se pudo completar la copia; se limpiaron los temporales.",
        "restore_target_exists": "El destino existe; usa --replace de forma explícita.",
        "restore_target_symlink": "El destino no puede ser un enlace simbólico.",
        "restore_target_not_regular": "El destino debe ser un archivo regular.",
        "restore_target_parent_missing": "El directorio del destino no existe.",
        "restore_target_parent_unsafe": "El directorio del destino debe ser propio y no escribible por terceros.",
        "restore_target_is_backup": "El destino no puede ser el propio archivo de copia.",
        "restore_target_reserved": "El destino corresponde a archivos internos de una instancia.",
        "restore_external_replace": "Solo se permite sustituir la base gestionada por esta instancia.",
        "sqlite_sidecar_present": "Hay archivos auxiliares de SQLite; revisa y cierra la base antes de continuar.",
        "backup_exceeds_event_limit": "La copia supera el límite de eventos configurado.",
        "backup_exceeds_database_limit": "La copia supera el límite de tamaño de SQLite configurado.",
        "restore_copy_hash_mismatch": "La verificación de la copia restaurada falló.",
    }

    def __init__(self, code: str) -> None:
        super().__init__(self._MESSAGES.get(code, "Operación de copia fallida."))
        self.code = code


def _backup_directory(state: Path, *, create: bool) -> Path:
    path = state / BACKUP_DIRECTORY
    if not path.exists() and not path.is_symlink():
        if not create:
            return path
        return private_directory(path)
    if not path.is_dir() or path.is_symlink():
        raise OperationError("El directorio de copias debe ser propio y no un enlace.")
    info = path.lstat()
    if info.st_uid != os.getuid() or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
        raise OperationError("El directorio de copias debe ser propio y privado (0700).")
    return path


def _metadata_name(name: str) -> str:
    return name + METADATA_SUFFIX


def _valid_name(name: str) -> str:
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise BackupError("invalid_backup_name")
    return name


def _digest(path: Path) -> str:
    value = sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK):
            value.update(chunk)
    return value.hexdigest()


def _fsync(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _check_sidecars(path: Path, *, allow_private: bool = False) -> None:
    for suffix in _SIDECARS:
        auxiliary = path.with_name(path.name + suffix)
        try:
            auxiliary.lstat()
        except FileNotFoundError:
            continue
        if not allow_private:
            raise BackupError("sqlite_sidecar_present")
        try:
            check_private_file(auxiliary)
        except FileNotFoundError:
            # An active SQLite connection can finish its transaction here.
            continue


def _inspect(path: Path) -> dict:
    """Read the Sanvic schema in immutable mode and return integrity/count metadata."""
    _check_sidecars(path)
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=2)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            check = db.execute("PRAGMA quick_check(1)").fetchone()
            if check != ("ok",):
                raise BackupError("backup_integrity_error")
            application_id = db.execute("PRAGMA application_id").fetchone()[0]
            schema_version = db.execute("PRAGMA user_version").fetchone()[0]
            if application_id != _APPLICATION_ID or not 1 <= schema_version <= len(_MIGRATIONS):
                raise BackupError("backup_incompatible_schema")
            events = db.execute("SELECT count(*) FROM events").fetchone()[0]
            reviews = db.execute("SELECT count(*) FROM reviews").fetchone()[0]
            bounds = db.execute("SELECT min(admitted_at_ns), max(admitted_at_ns) FROM events").fetchone()
    except BackupError:
        raise
    except (sqlite3.Error, ValueError):
        raise BackupError("backup_corrupt") from None
    return {
        "schema_version": schema_version,
        "application_id": application_id,
        "events": events,
        "reviews": reviews,
        "oldest_event_ns": bounds[0],
        "newest_event_ns": bounds[1],
        "sqlite_version": sqlite3.sqlite_version,
    }


def _metadata(path: Path) -> dict:
    try:
        value = read_json(path)
    except FileNotFoundError:
        raise BackupError("backup_missing_metadata") from None
    except (OSError, ValueError, TypeError):
        raise BackupError("backup_invalid_metadata") from None
    if not isinstance(value, dict):
        raise BackupError("backup_invalid_metadata")
    numbers = ("format", "created_at_unix", "size_bytes", "schema_version", "application_id",
               "events", "reviews", "retention_seconds")
    if (any(type(value.get(key)) is not int or value[key] < 0 for key in numbers)
            or value["format"] != _FORMAT
            or not isinstance(value.get("sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", value["sha256"])
            or any(value.get(key) is not None and (type(value[key]) is not int or value[key] < 0)
                   for key in ("oldest_event_ns", "newest_event_ns"))):
        raise BackupError("backup_invalid_metadata")
    try:
        created = datetime.fromtimestamp(value["created_at_unix"], timezone.utc)
    except (ValueError, OverflowError, OSError):
        raise BackupError("backup_invalid_metadata") from None
    if value.get("created_at_utc") != created.isoformat():
        raise BackupError("backup_invalid_metadata")
    return value


def _entry(directory: Path, name: str) -> dict:
    _valid_name(name)
    database = directory / name
    metadata_path = directory / _metadata_name(name)
    if not database.is_file() or not metadata_path.is_file():
        raise BackupError("backup_missing")
    check_private_file(database)
    check_private_file(metadata_path)
    metadata = _metadata(metadata_path)
    if metadata.get("name") != name:
        raise BackupError("backup_metadata_mismatch")
    size = database.stat().st_size
    if metadata.get("size_bytes") != size:
        raise BackupError("backup_size_mismatch")
    return {"name": name, "database": database, "metadata_path": metadata_path,
            "metadata": metadata, "size_bytes": size}


def verify(state: Path, name: str) -> dict:
    """Fully validate one backup: metadata, size, SHA-256, schema and SQLite integrity."""
    directory = _backup_directory(state, create=False)
    entry = _entry(directory, _valid_name(name))
    metadata = entry["metadata"]
    if metadata.get("sha256") != _digest(entry["database"]):
        raise BackupError("backup_hash_mismatch")
    inspected = _inspect(entry["database"])
    for key in ("schema_version", "application_id", "events", "reviews",
                "oldest_event_ns", "newest_event_ns"):
        if metadata.get(key) != inspected[key]:
            raise BackupError("backup_metadata_mismatch")
    return {**metadata, "valid": True, "integrity": "ok"}


def _scan(directory: Path) -> list[dict]:
    if not directory.exists():
        return []
    if not directory.is_dir() or directory.is_symlink():
        raise OperationError("El directorio de copias debe ser propio y no un enlace.")
    entries = []
    for database in directory.glob("backup-*" + BACKUP_SUFFIX):
        try:
            entries.append(_entry(directory, database.name))
        except (OperationError, OSError, ValueError):
            try:
                info = database.lstat()
            except FileNotFoundError:
                continue
            entries.append({"name": database.name, "database": database, "metadata": {},
                            "size_bytes": info.st_size if stat.S_ISREG(info.st_mode) else 0,
                            "invalid": True})
    entries.sort(key=lambda item: (item["metadata"].get("created_at_unix", 0), item["name"]), reverse=True)
    return entries


def _delete_entry(entry: dict) -> None:
    entry["database"].unlink(missing_ok=True)
    metadata_path = entry["database"].with_name(_metadata_name(entry["database"].name))
    metadata_path.unlink(missing_ok=True)


def _plan_prune(entries: list[dict], config: Config, *, keep: int, incoming: int, now: int) -> list[dict]:
    """Plan retention/quota deletions without touching files until a backup succeeds."""
    valid = [entry for entry in entries if not entry.get("invalid")]
    selected = set()
    cutoff = now - config.backup_max_age_days * 86_400
    for entry in valid:
        if entry["metadata"].get("created_at_unix", 0) < cutoff:
            selected.add(entry["name"])
    retained = [entry for entry in valid if entry["name"] not in selected]
    for entry in retained[keep:]:
        selected.add(entry["name"])
    total = sum(entry["size_bytes"] for entry in entries if entry["name"] not in selected)
    limit = config.backup_max_mib * 1024**2
    for entry in reversed(valid):
        if total + incoming <= limit:
            break
        if entry["name"] not in selected:
            selected.add(entry["name"])
            total -= entry["size_bytes"]
    if total + incoming > limit:
        raise BackupError("backup_quota_exceeded")
    return [entry for entry in valid if entry["name"] in selected]


def _cleanup_temporary(directory: Path, *, now: float | None = None) -> None:
    """Remove leftovers from an interrupted operation; final files are never touched."""
    if not directory.exists():
        return
    moment = time.time() if now is None else now
    for temporary in directory.glob(".*.tmp"):
        try:
            if temporary.is_file() and not temporary.is_symlink() and moment - temporary.stat().st_mtime > _STALE_TEMP_SECONDS:
                temporary.unlink()
        except OSError:
            continue


def _cleanup_restore_temporary(directory: Path, *, target_name: str, now: float | None = None) -> None:
    """Remove stale restore copies left next to a destination by an interrupted process."""
    moment = time.time() if now is None else now
    for temporary in directory.glob(".*.restore.tmp"):
        if not re.fullmatch(rf"\.{re.escape(target_name)}-[a-z0-9_]{{8}}\.restore\.tmp", temporary.name):
            continue
        try:
            if temporary.is_file() and not temporary.is_symlink() and moment - temporary.stat().st_mtime > _STALE_TEMP_SECONDS:
                temporary.unlink()
        except OSError:
            continue


def _remove_temporary_database(path: Path) -> None:
    for suffix in (*_SIDECARS, ""):
        path.with_name(path.name + suffix).unlink(missing_ok=True)


def create(state: Path, config: Config, *, label: str | None = None, clock=None) -> dict:
    """Create a consistent copy without stopping the services that read/write SQLite."""
    with lock(state / "backups.lock") as lease:
        if lease is None:
            raise OperationError("Otra operación de copias está en curso.")
        return _create(state, config, label=label, clock=clock)


def snapshot(source_path: Path, target: Path, *, max_bytes: int | None = None) -> None:
    """Write a consistent snapshot to a new private file."""
    check_private_file(source_path)
    _check_sidecars(source_path, allow_private=True)
    os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    deadline = time.monotonic() + 30

    with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True, timeout=2)) as source:
        source.execute("PRAGMA trusted_schema = OFF")
        page_size = source.execute("PRAGMA page_size").fetchone()[0]

        def progress(status: int, remaining: int, total: int) -> None:
            if max_bytes is not None and total * page_size > max_bytes:
                raise BackupError("backup_quota_exceeded")
            if time.monotonic() >= deadline:
                raise BackupError("backup_failed")

        with closing(sqlite3.connect(target)) as destination:
            source.backup(destination, pages=128, progress=progress)
            if destination.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
                raise BackupError("backup_failed")


def _create(state: Path, config: Config, *, label: str | None, clock) -> dict:
    if label is not None and (not isinstance(label, str) or not _LABEL.fullmatch(label)):
        raise BackupError("invalid_backup_label")
    source_path = database_path(state, config)
    if not source_path.is_file() or source_path.is_symlink():
        raise BackupError("source_database_missing")
    check_private_file(source_path)
    _check_sidecars(source_path, allow_private=True)
    directory = _backup_directory(state, create=True)
    _cleanup_temporary(directory)
    now = int(time.time() if clock is None else clock())
    source_size = source_path.stat().st_size
    limit = config.backup_max_mib * 1024**2
    if source_size > limit:
        raise BackupError("source_exceeds_backup_quota")
    _plan_prune(_scan(directory), config, keep=config.backup_keep - 1, incoming=source_size, now=now)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    name = f"backup-{stamp}-{uuid4().hex[:8]}{BACKUP_SUFFIX}"
    database = directory / name
    metadata_path = directory / _metadata_name(name)
    temporary_database = directory / f".{name}-{uuid4().hex}.tmp"
    temporary_metadata = directory / f".{_metadata_name(name)}-{uuid4().hex}.tmp"
    try:
        try:
            snapshot(source_path, temporary_database)
            observed = temporary_database.stat().st_size
            if observed > limit:
                raise BackupError("backup_quota_exceeded")
            planned = _plan_prune(_scan(directory), config, keep=config.backup_keep - 1,
                                  incoming=observed, now=now)
            inspected = _inspect(temporary_database)
            metadata = {
                "format": _FORMAT,
                "name": name,
                "created_at_unix": now,
                "created_at_utc": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                "source_database": config.database,
                "label": label,
                "size_bytes": observed,
                "sha256": _digest(temporary_database),
                **inspected,
                "retention_seconds": config.retention_seconds,
            }
            write_json(temporary_metadata, metadata)
            _fsync(temporary_database)
            _fsync(temporary_metadata)
            os.link(temporary_database, database)
            try:
                os.link(temporary_metadata, metadata_path)
            except OSError:
                database.unlink(missing_ok=True)
                raise
        except (sqlite3.Error, OSError, ValueError) as error:
            raise BackupError("backup_failed") from error
    finally:
        _remove_temporary_database(temporary_database)
        temporary_metadata.unlink(missing_ok=True)
    _fsync(directory)
    deleted = [entry["name"] for entry in planned]
    for entry in planned:
        _delete_entry(entry)
    _cleanup_temporary(directory)
    _fsync(directory)
    return {**metadata, "deleted_by_retention": deleted}


def list_backups(state: Path, config: Config | None = None) -> list[dict]:
    """List known copies with cheap metadata checks; use verify for SHA-256 integrity."""
    directory = _backup_directory(state, create=False)
    if not directory.exists():
        return []
    result = []
    for entry in _scan(directory):
        if entry.get("invalid"):
            result.append({"name": entry["name"], "valid": False, "reason": "invalid_metadata_or_file"})
            continue
        metadata = entry["metadata"]
        result.append({
            "name": entry["name"],
            "valid": True,
            "created_at_unix": metadata.get("created_at_unix"),
            "created_at_utc": metadata.get("created_at_utc"),
            "label": metadata.get("label"),
            "size_bytes": metadata.get("size_bytes"),
            "sha256": metadata.get("sha256"),
            "schema_version": metadata.get("schema_version"),
            "events": metadata.get("events"),
            "reviews": metadata.get("reviews"),
            "integrity": "metadata_ok",
        })
    return result


def _restore_target(state: Path, config: Config, target: Path | None) -> Path:
    if target is None:
        return database_path(state, config)
    path = Path(target).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    if path.is_symlink():
        raise BackupError("restore_target_symlink")
    if path.exists() and not path.is_file():
        raise BackupError("restore_target_not_regular")
    if not path.parent.is_dir():
        raise BackupError("restore_target_parent_missing")
    parent = path.parent.resolve()
    info = parent.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise BackupError("restore_target_parent_unsafe")
    return parent / path.name


def restore(state: Path, config: Config, name: str, *, target: Path | None = None,
            replace: bool = False) -> dict:
    """Validate, migrate and purge a copy in a temporary file before atomic publication.

    The destination must not be active. A failed validation never modifies an existing
    database because os.replace only runs after every check and the retention purge.
    """
    with lock(state / "services.lock") as stopped:
        if stopped is None:
            raise OperationError("La instancia está activa; detén los servicios primero.")
        with lock(state / "backups.lock") as lease:
            if lease is None:
                raise OperationError("Otra operación de copias está en curso.")
            return _restore(state, config, name, target=target, replace=replace)


def _restore(state: Path, config: Config, name: str, *, target: Path | None, replace: bool) -> dict:
    metadata = verify(state, name)
    directory = _backup_directory(state, create=False)
    source = directory / _valid_name(name)
    return publish_restore(state, config, source, metadata, target=target, replace=replace)


def publish_restore(state: Path, config: Config, source: Path, metadata: dict, *,
                    target: Path | None, replace: bool) -> dict:
    """Publish a validated snapshot while the caller holds service and backup locks."""
    directory = _backup_directory(state, create=False)
    destination = _restore_target(state, config, target)
    if destination.is_symlink():
        raise BackupError("restore_target_symlink")
    if destination.is_relative_to(directory.resolve()):
        raise BackupError("restore_target_is_backup")
    managed = destination == state.resolve() / config.database
    marker = state / "maintenance"
    if managed and (config.synthetic_maintenance or marker.exists() or marker.is_symlink()):
        raise BackupError("restore_target_in_maintenance")
    if destination.is_relative_to(state.resolve()) and not managed:
        raise BackupError("restore_target_reserved")
    if destination.name.endswith(_SIDECARS):
        raise BackupError("restore_target_reserved")
    if destination.exists() and not replace:
        raise BackupError("restore_target_exists")
    if replace and not managed:
        raise BackupError("restore_external_replace")
    if managed:
        database_path(state, config)
    _check_sidecars(destination)
    if metadata["events"] > config.max_events:
        raise BackupError("backup_exceeds_event_limit")
    if metadata["size_bytes"] > config.max_db_mib * 1024**2:
        raise BackupError("backup_exceeds_database_limit")
    _cleanup_restore_temporary(destination.parent, target_name=destination.name)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}-", suffix=".restore.tmp", dir=destination.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(source, temporary)
        if _digest(temporary) != metadata["sha256"]:
            raise BackupError("restore_copy_hash_mismatch")
        _inspect(temporary)
        credentials = access_path(state) / "credentials.json"
        repository = Repository(Settings(
            temporary, credentials, config.max_events, config.max_db_mib,
            config.retention_seconds, config.sweep_seconds,
        ))
        try:
            repository.initialize()
            purge = repository.purge_expired()
        except StorageError as error:
            raise BackupError(error.code) from None
        inspected = _inspect(temporary)
        restored_digest = _digest(temporary)
        _fsync(temporary)
        _check_sidecars(destination)
        if replace:
            database_path(state, config)
            temporary.replace(destination)
        else:
            try:
                os.link(temporary, destination)
            except FileExistsError:
                raise BackupError("restore_target_exists") from None
        _fsync(destination.parent)
        return {
            **metadata,
            "valid": True,
            "restored_to": str(destination),
            "restored_sha256": restored_digest,
            "restored_events": inspected["events"],
            "restored_reviews": inspected["reviews"],
            "purged_events": purge.events,
            "purged_reviews": purge.reviews,
        }
    finally:
        _remove_temporary_database(temporary)
