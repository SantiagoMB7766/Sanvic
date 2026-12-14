"""SQLite repository; event admission and review decisions are atomic."""

from collections import deque
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager, nullcontext
from dataclasses import asdict, dataclass
import json
import os
import sqlite3
from threading import Condition
import time
from uuid import uuid4

from sanvic.action_events import ActionEvent
from sanvic.alerts import (
    Alert, AlertError, Review, ReviewRequest, SyntheticEvent, SyntheticMetadata, read_clock_ns,
)

from .config import Settings
from .maintenance import Admission, MaintenanceError, fingerprint


_APPLICATION_ID = 0x53414E56
_MIGRATIONS = (
    (
        """CREATE TABLE events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL UNIQUE,
            alert_id TEXT NOT NULL UNIQUE,
            event_json TEXT NOT NULL,
            admitted_at_ns INTEGER NOT NULL CHECK(admitted_at_ns >= 0)
        )""",
        "CREATE INDEX events_retention ON events(admitted_at_ns)",
        """CREATE TABLE reviews (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            event_seq INTEGER NOT NULL UNIQUE REFERENCES events(seq) ON DELETE CASCADE,
            decision TEXT NOT NULL CHECK(decision IN ('confirmed_observation', 'dismissed')),
            principal TEXT NOT NULL,
            reason_code TEXT NOT NULL CHECK(
                (decision = 'confirmed_observation' AND reason_code = 'visible_example')
                OR (decision = 'dismissed' AND reason_code IN ('insufficient_evidence', 'test_discard'))
            ),
            reviewed_at_ns INTEGER NOT NULL CHECK(reviewed_at_ns >= 0)
        )""",
    ),
)
_ALERTS = """
    SELECT events.*, reviews.seq AS review_seq, decision, principal, reason_code, reviewed_at_ns
    FROM events LEFT JOIN reviews ON reviews.event_seq = events.seq
"""
_ACTION_KIND = "COALESCE(json_extract(events.event_json, '$.kind'), '') = 'observable_action'"
_AUDIT = """
    SELECT reviews.seq AS review_seq, alert_id, decision, principal, reason_code, reviewed_at_ns
    FROM reviews JOIN events ON events.seq = reviews.event_seq
    WHERE reviews.seq > ? ORDER BY reviews.seq LIMIT ?
"""


class StorageError(RuntimeError):
    def __init__(self, code: str = "storage_unavailable") -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class StoredAlert:
    alert_id: str
    sequence: int
    admitted_at_ns: int
    alert: Alert


@dataclass(frozen=True, slots=True)
class Deletion:
    events: int
    reviews: int
    at_ns: int


def _read_review(row: sqlite3.Row) -> Review:
    return Review(
        row["alert_id"], "pending_review", row["decision"], 1, row["principal"],
        row["reason_code"], row["reviewed_at_ns"], row["review_seq"],
    )


def _read_alert(row: sqlite3.Row) -> StoredAlert:
    try:
        data = json.loads(row["event_json"])
        if data.get("kind") == "observable_action":
            event = ActionEvent.model_validate(data)
        else:
            metadata = data.pop("metadata")
            event = SyntheticEvent(**data, metadata=SyntheticMetadata(**metadata) if metadata is not None else None)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise StorageError() from None
    review = _read_review(row) if row["review_seq"] is not None else None
    alert = Alert(event, review.state, review.revision, review) if review is not None else Alert(event)
    return StoredAlert(row["alert_id"], row["seq"], row["admitted_at_ns"], alert)


class Repository:
    def __init__(self, settings: Settings, *, clock_ns: Callable[[], int] = time.time_ns) -> None:
        self._settings = settings
        self._clock = clock_ns
        self._uri = settings.db_path.resolve().as_uri() + "?mode=rw"
        self._admission = Admission(settings.db_path) if settings.synthetic_maintenance else None
        self._changed = Condition()
        self._writers: deque[object] = deque()

    @contextmanager
    def _write_turn(self) -> Iterator[float]:
        # SQLite's busy handler can repeatedly yield to a newer connection.
        # Queue before taking a maintenance lease; never retry a transaction.
        ticket = object()
        deadline = time.monotonic() + 1.0
        with self._changed:
            self._writers.append(ticket)
        try:
            with self._changed:
                self._changed.wait_for(lambda: self._writers[0] is ticket,
                                       timeout=deadline - time.monotonic())
                remaining = deadline - time.monotonic()
                if remaining <= 0 or self._writers[0] is not ticket:
                    raise StorageError()
            yield remaining
        finally:
            with self._changed:
                self._writers.remove(ticket)
                self._changed.notify_all()

    def initialize(self) -> None:
        """Create a private database file and apply migrations in a single transaction."""
        if self._admission is not None:
            if fingerprint(self._settings.db_path) != self._admission.read()["ddl_sha256"]:
                raise StorageError("incompatible_schema")
            return
        try:
            fd = os.open(self._settings.db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        except OSError:
            raise StorageError() from None
        else:
            os.close(fd)

        with self._transaction(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            application_id = db.execute("PRAGMA application_id").fetchone()[0]
            if application_id == 0 and version == 0:
                if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone() is not None:
                    raise StorageError("incompatible_schema")
                db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
            elif application_id != _APPLICATION_ID or not 1 <= version <= len(_MIGRATIONS):
                raise StorageError("incompatible_schema")
            for number, migration in enumerate(_MIGRATIONS[version:], version + 1):
                for statement in migration:
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {number}")

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        try:
            lease = self._admission.write() if write and self._admission is not None else nullcontext()
            turn = self._write_turn() if write else nullcontext(1.0)
            with turn as timeout, lease, closing(sqlite3.connect(
                self._uri, uri=True, timeout=timeout, isolation_level=None,
            )) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                db.execute("PRAGMA trusted_schema = OFF")
                if write:
                    db.execute("PRAGMA secure_delete = ON")
                    page_size = db.execute("PRAGMA page_size").fetchone()[0]
                    max_pages = self._settings.max_db_mib * 1024**2 // page_size
                    # SQLite does not accept a bind parameter for PRAGMA.
                    if db.execute(f"PRAGMA max_page_count = {max_pages}").fetchone()[0] > max_pages:
                        raise StorageError("storage_full")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    yield db
                    db.commit()
                except BaseException:
                    db.rollback()
                    raise
        except (MaintenanceError, OSError):
            raise StorageError("storage_unavailable") from None
        except sqlite3.Error as exc:
            is_full = getattr(exc, "sqlite_errorcode", None) == getattr(sqlite3, "SQLITE_FULL", 13)
            code = "storage_full" if is_full else "storage_unavailable"
            raise StorageError(code) from None

    def healthy(self) -> None:
        with self._transaction() as db:
            db.execute("SELECT seq FROM events LIMIT 1").fetchone()

    def submit(self, event: SyntheticEvent | ActionEvent) -> tuple[StoredAlert, bool]:
        with self._transaction(write=True) as db:
            row = db.execute(_ALERTS + " WHERE events.event_id = ?", (event.event_id,)).fetchone()
            if row is not None:
                stored = _read_alert(row)
                if stored.alert.event != event:
                    raise AlertError("id_conflict")
                return stored, False
            if db.execute("SELECT count(*) FROM events").fetchone()[0] >= self._settings.max_events:
                raise AlertError("queue_full")
            alert_id, admitted_at_ns = uuid4().hex, read_clock_ns(self._clock)
            seq = db.execute(
                "INSERT INTO events(event_id, alert_id, event_json, admitted_at_ns) VALUES (?, ?, ?, ?)",
                (event.event_id, alert_id, event.model_dump_json() if isinstance(event, ActionEvent) else json.dumps(asdict(event), separators=(",", ":")), admitted_at_ns),
            ).lastrowid
            if seq is None:
                raise StorageError()
            return StoredAlert(alert_id, seq, admitted_at_ns, Alert(event)), True

    def _find(self, db: sqlite3.Connection, alert_id: str, *, actions: bool = False) -> StoredAlert:
        kind = _ACTION_KIND if actions else f"NOT ({_ACTION_KIND})"
        row = db.execute(_ALERTS + " WHERE events.alert_id = ? AND " + kind, (alert_id,)).fetchone()
        if row is None:
            raise AlertError("alert_not_found")
        return _read_alert(row)

    def get(self, alert_id: str, *, actions: bool = False) -> StoredAlert:
        with self._transaction() as db:
            return self._find(db, alert_id, actions=actions)

    def list_alerts(self, cursor: int, limit: int, *, pending_only: bool, actions: bool = False) -> list[StoredAlert]:
        clause = "AND reviews.seq IS NULL" if pending_only else ""
        kind = _ACTION_KIND if actions else f"NOT ({_ACTION_KIND})"
        with self._transaction() as db:
            rows = db.execute(
                _ALERTS + " WHERE events.seq > ? AND " + kind + " " + clause + " ORDER BY events.seq LIMIT ?",
                (cursor, limit),
            )
            return [_read_alert(row) for row in rows]

    def review(self, request: ReviewRequest, *, actions: bool = False) -> StoredAlert:
        with self._transaction(write=True) as db:
            stored = self._find(db, request.alert_id, actions=actions)
            if request.needs_transition(stored.alert):
                db.execute(
                    """INSERT INTO reviews(event_seq, decision, principal, reason_code, reviewed_at_ns)
                       VALUES (?, ?, ?, ?, ?)""",
                    (stored.sequence, request.decision, request.audit_ref, request.reason_code,
                     read_clock_ns(self._clock)),
                )
                # The review row is the audit record and the sole source of current state.
                return self._find(db, request.alert_id, actions=actions)
            return stored

    def audit(self, cursor: int, limit: int) -> list[Review]:
        with self._transaction() as db:
            return [_read_review(row) for row in db.execute(_AUDIT, (cursor, limit))]

    def delete(self, alert_id: str) -> Deletion:
        with self._transaction(write=True) as db:
            return self._delete(db, "alert_id = ?", alert_id, read_clock_ns(self._clock))

    def purge_expired(self) -> Deletion:
        with self._transaction(write=True) as db:
            now = read_clock_ns(self._clock)
            cutoff = now - self._settings.retention_seconds * 1_000_000_000
            return self._delete(db, "admitted_at_ns <= ?", cutoff, now)

    def _delete(self, db: sqlite3.Connection, predicate: str, value: str | int, now: int) -> Deletion:
        # Predicate is fixed by the two operations above; all values are bound.
        reviews = db.execute(
            "SELECT count(*) FROM reviews WHERE event_seq IN (SELECT seq FROM events WHERE " + predicate + ")",
            (value,),
        ).fetchone()[0]
        events = db.execute("DELETE FROM events WHERE " + predicate, (value,)).rowcount
        if events:
            remaining = db.execute("SELECT 1 FROM events WHERE " + predicate + " LIMIT 1", (value,)).fetchone()
            if remaining is not None or db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise StorageError("deletion_not_verified")
        return Deletion(events, reviews, now)
