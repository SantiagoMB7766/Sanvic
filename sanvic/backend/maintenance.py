"""Durable write admission for the opt-in synthetic backend."""

from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import NamedTemporaryFile
from time import time_ns


class MaintenanceError(RuntimeError):
    pass


_PHASES = ("open", "paused", "drained", "verified")


def _unique_pairs(pairs: list[tuple]) -> dict:
    record: dict = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("duplicate_maintenance_field")
        record[key] = value
    return record


def fingerprint(database: Path) -> str:
    if not database.is_file() or database.is_symlink():
        raise MaintenanceError("invalid_database")
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("BEGIN")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute(
            "PRAGMA foreign_key_check"
        ).fetchone() is not None:
            raise MaintenanceError("invalid_database")
        ddl = db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name").fetchall()
        identity = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if identity != 0x53414E56 or version != 1:
            raise MaintenanceError("unsupported_schema")
        return sha256(json.dumps([identity, version, ddl], separators=(",", ":")).encode()).hexdigest()


class Admission:
    def __init__(self, database: Path) -> None:
        self.database = database
        self.directory = database.parent / "maintenance"

    def _open(self, name: str) -> int:
        directory = self.directory.lstat()
        if not stat.S_ISDIR(directory.st_mode) or directory.st_mode & 0o077 or directory.st_uid != os.getuid():
            raise MaintenanceError("unsafe_maintenance_directory")
        fd = os.open(self.directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid() or info.st_nlink != 1:
            os.close(fd)
            raise MaintenanceError("unsafe_maintenance_file")
        return fd

    @contextmanager
    def _lease(self, name: str, *, shared: bool = False):
        import fcntl

        with os.fdopen(self._open(name), "rb") as stream:
            mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            try:
                fcntl.flock(stream, mode | fcntl.LOCK_NB)
            except BlockingIOError:
                raise MaintenanceError("operations_in_progress") from None
            yield

    def read(self) -> dict:
        try:
            with os.fdopen(self._open("state.json"), "rb") as stream:
                data = stream.read(4097)
            if len(data) > 4096:
                raise ValueError("maintenance_record_too_large")
            state = json.loads(data, object_pairs_hook=_unique_pairs)
            history = state["history"]
            valid = (set(state) == {"format", "phase", "ddl_sha256", "history"} and type(state["format"]) is int
                     and state["format"] == 1 and state["phase"] in _PHASES
                     and isinstance(history, list) and 1 <= len(history) <= 16
                     and all(isinstance(row, dict) and set(row) == {"phase", "at_ns"} and row["phase"] in _PHASES
                             and type(row["at_ns"]) is int and row["at_ns"] >= 0 for row in history)
                     and history[-1]["phase"] == state["phase"]
                     and re.fullmatch(r"[a-f0-9]{64}", state["ddl_sha256"]))
        except (OSError, ValueError, TypeError, KeyError):
            valid = False
        if not valid:
            raise MaintenanceError("ambiguous_maintenance_state")
        return state

    def _record(self, phase: str, digest: str, history: list[dict]) -> dict:
        state = {"format": 1, "phase": phase, "ddl_sha256": digest,
                 "history": [*history[-15:], {"phase": phase, "at_ns": time_ns()}]}
        with NamedTemporaryFile(mode="w", dir=self.directory, delete=False) as stream:
            tmp = Path(stream.name)
            try:
                json.dump(state, stream)
                stream.flush()
                os.fsync(stream.fileno())
                tmp.replace(self.directory / "state.json")
                self._sync(self.directory)
            finally:
                tmp.unlink(missing_ok=True)
        return state

    @staticmethod
    def _sync(directory: Path) -> None:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def initialize(self) -> dict:
        digest = fingerprint(self.database)
        self.directory.mkdir(mode=0o700)
        for name in ("writes.lock", "controller.lock"):
            os.close(os.open(self.directory / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        state = self._record("paused", digest, [])
        self._sync(self.directory.parent)
        return state

    @contextmanager
    def write(self):
        if self.read()["phase"] != "open":
            raise MaintenanceError("writes_paused")
        with self._lease("writes.lock", shared=True):
            if self.read()["phase"] != "open":
                raise MaintenanceError("writes_paused")
            yield

    def advance(self, action: str) -> dict:
        expected, target = {
            "pause": ("open", "paused"), "drain": ("paused", "drained"),
            "verify": ("drained", "verified"), "resume": ("verified", "open"),
        }[action]
        with self._lease("controller.lock"):
            current = self.read()
            if current["phase"] != expected:
                raise MaintenanceError("unexpected_phase")
            digest = current["ddl_sha256"]
            if action == "pause":
                return self._record(target, digest, current["history"])
            with self._lease("writes.lock"):
                if action in ("verify", "resume") and fingerprint(self.database) != digest:
                    raise MaintenanceError("schema_changed")
                return self._record(target, digest, current["history"])
