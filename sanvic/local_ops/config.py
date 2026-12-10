"""Private instance state and validated local settings."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import errno
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time

from sanvic.backend.config import Settings

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE = ROOT / "data/local-ops"
ROLES = {"ingest": "ingest", "reader": "reader", "reviewer": "reviewer", "audit": "admin"}
_MAX_JSON_BYTES = 64 * 1024
# An atomic replace can retire the inode between open and fstat. Retry only
# for that transient state; a persistent or multiply-linked file is refused.
_JSON_RETRY_DELAYS_S = (0, .001, .002, .004, .008)


class OperationError(Exception):
    """A message safe to display without raw service output."""


class JsonSnapshotBusy(OperationError):
    """Every validated descriptor was retired before it could be read."""


def private_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise OperationError("El directorio de instancia debe ser propio, privado (0700) y no un enlace.")
    return path.resolve()


def check_private_file(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise OperationError(f"Archivo de instancia inseguro: {path.name}.")


def _open_private(path: Path) -> int:
    # O_NONBLOCK keeps a planted FIFO from blocking before fstat can reject it;
    # it has no effect on regular files.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        return os.open(path, flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise OperationError(f"Archivo de instancia inseguro: {path.name}.") from None
        raise


def read_json(path: Path) -> object:
    # Validate and read through one descriptor. Checking the path and then
    # opening it separately races with write_json's atomic replace.
    for delay in _JSON_RETRY_DELAYS_S:
        if delay:
            time.sleep(delay)
        descriptor = _open_private(path)
        try:
            info = os.fstat(descriptor)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077):
                raise OperationError(f"Archivo de instancia inseguro: {path.name}.")
            if info.st_nlink == 0:
                continue
            if info.st_nlink != 1:
                raise OperationError(f"Archivo de instancia inseguro: {path.name}.")
            data = bytearray()
            while len(data) <= _MAX_JSON_BYTES:
                chunk = os.read(descriptor, _MAX_JSON_BYTES + 1 - len(data))
                if not chunk:
                    break
                data += chunk
        finally:
            os.close(descriptor)
        if len(data) > _MAX_JSON_BYTES:
            return None
        try:
            return json.loads(data)
        except RecursionError:
            raise ValueError("JSON de instancia demasiado anidado.") from None
    raise JsonSnapshotBusy(f"Archivo de instancia inestable: {path.name}. Reintenta la consulta.")


def write_json(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}-{secrets.token_hex(8)}.tmp")
    try:
        with os.fdopen(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
            json.dump(value, stream, indent=2, allow_nan=False)
            stream.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def lock(path: Path) -> Iterator[int | None]:
    import fcntl

    # Locks are never unlinked: all processes must lock the same inode.
    with os.fdopen(os.open(path, os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600), "r+") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise OperationError("Archivo de bloqueo de instancia inseguro.")
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
        else:
            yield stream.fileno()


@dataclass(frozen=True)
class Config:
    backend_port: int = 18000
    frontend_port: int = 15174
    database: str = "demo.sqlite3"
    max_events: int = 10_000
    max_db_mib: int = 32
    retention_seconds: int = 604_800
    sweep_seconds: int = 60
    startup_seconds: int = 12
    restart_attempts: int = 1
    watchdog: bool = True
    health_interval_seconds: int = 15
    health_failures: int = 3
    health_grace_seconds: int = 30
    backup_keep: int = 10
    backup_max_mib: int = 64
    backup_max_age_days: int = 30
    log_level: str = "info"
    environment: str = "synthetic"
    synthetic_maintenance: bool = False

    def __post_init__(self) -> None:
        if (any(type(port) is not int or not 1024 <= port <= 65535
                for port in (self.backend_port, self.frontend_port))
                or self.backend_port == self.frontend_port):
            raise OperationError("Usa dos puertos distintos entre 1024 y 65535.")
        if not isinstance(self.database, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.sqlite3", self.database):
            raise OperationError("database debe ser un nombre local como demo.sqlite3 dentro de la instancia.")
        if self.environment != "synthetic" or self.log_level not in ("info", "warning"):
            raise OperationError("environment debe ser synthetic y log_level info o warning.")
        if type(self.startup_seconds) is not int or not 2 <= self.startup_seconds <= 30:
            raise OperationError("startup_seconds debe ser un entero entre 2 y 30.")
        if type(self.restart_attempts) is not int or not 0 <= self.restart_attempts <= 3:
            raise OperationError("restart_attempts debe ser un entero entre 0 y 3.")
        if type(self.watchdog) is not bool:
            raise OperationError("watchdog debe ser true o false.")
        if type(self.synthetic_maintenance) is not bool:
            raise OperationError("synthetic_maintenance debe ser true o false.")
        if type(self.health_interval_seconds) is not int or not 1 <= self.health_interval_seconds <= 300:
            raise OperationError("health_interval_seconds debe ser un entero entre 1 y 300.")
        if type(self.health_failures) is not int or not 1 <= self.health_failures <= 10:
            raise OperationError("health_failures debe ser un entero entre 1 y 10.")
        if type(self.health_grace_seconds) is not int or not 0 <= self.health_grace_seconds <= 300:
            raise OperationError("health_grace_seconds debe ser un entero entre 0 y 300.")
        if type(self.backup_keep) is not int or not 1 <= self.backup_keep <= 100:
            raise OperationError("backup_keep debe ser un entero entre 1 y 100.")
        if type(self.backup_max_mib) is not int or not 1 <= self.backup_max_mib <= 1024:
            raise OperationError("backup_max_mib debe ser un entero entre 1 y 1.024.")
        if type(self.backup_max_age_days) is not int or not 1 <= self.backup_max_age_days <= 3650:
            raise OperationError("backup_max_age_days debe ser un entero entre 1 y 3.650.")
        try:
            self.backend_settings(Path("."), Path("."))
        except ValueError:
            raise OperationError("Límites de eventos, DB o retención fuera de rango; consulta docs/LOCAL_OPS.md.") from None

    def backend_settings(self, db: Path, credentials: Path) -> Settings:
        return Settings(db, credentials, self.max_events, self.max_db_mib, self.retention_seconds, self.sweep_seconds)


def load_config(state: Path, *, create: bool = False) -> Config:
    path = state / "config.json"
    if create and not path.exists():
        write_json(path, asdict(Config()))
    try:
        values = read_json(path)
        if not isinstance(values, dict):
            raise TypeError
        return Config(**values)
    except FileNotFoundError:
        raise OperationError("Falta config.json. Ejecuta init o install primero.") from None
    except (TypeError, ValueError):
        raise OperationError("config.json inválido: comprueba los nombres, tipos y rangos.") from None


def database_path(state: Path, config: Config) -> Path:
    path = state / config.database
    if path.exists() or path.is_symlink():
        check_private_file(path)
    return path


def access_path(state: Path) -> Path:
    try:
        generation = read_json(state / "access.json")
    except FileNotFoundError:
        raise OperationError("Faltan credenciales: ejecuta install o renew con los servicios detenidos.") from None
    if not isinstance(generation, str) or not re.fullmatch(r"access-[a-f0-9]{16}", generation):
        raise OperationError("Referencia de credenciales inválida.")
    return private_directory(state / generation)
