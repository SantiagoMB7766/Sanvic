"""Disposable SQLite exercise for DEC-M-R02-RETIRE r1, not a Studio authority.

Use a private database separate from Jobs and a trusted external high-water
mark. No database discovery, automatic recovery, media or model activation.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
import re
import sqlite3

from tools.mvp16 import canonical, fingerprint


def _digest(value: str) -> bool:
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class Lease:
    model: str
    version: str
    recipe: str
    scope: str
    expires: int

    def __post_init__(self):
        if (not _digest(self.model) or not _digest(self.recipe)
                or not all(type(v) is str and v.strip() for v in (self.version, self.scope))
                or type(self.expires) is not int or self.expires <= 0):
            raise ValueError("Invalid candidate lease")


@dataclass(frozen=True)
class State:
    generation: int = 0
    active: Lease | None = None
    draining: Lease | None = None
    retired: tuple[str, ...] = ()

    @property
    def seal(self) -> str:
        return fingerprint(asdict(self))


class Fixture:
    """Single custody domain; separate connections contend at BEGIN IMMEDIATE.

    The external witness acknowledges authority transitions *after* commit.
    While authority differs from the witness, operations fail closed. The witness
    does not cover receipts, so restoring the same authority can lose deduplication.
    Never recover the witness from this DB. Clock and resource checks are trusted inputs.
    """

    def __init__(self, db: sqlite3.Connection, witness: Callable[[], str], now: Callable[[], int]):
        self.db = db
        self.witness = witness
        self.now = now

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        if self.db.in_transaction or getattr(self.db, "autocommit", None) is True:
            raise RuntimeError("Dedicated custody connection required")
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            yield

    def provision(self) -> State:
        """Only for a new laboratory fixture; never part of reopen."""
        state = State()
        with self._transaction():
            if self.witness() != state.seal:
                raise PermissionError("Existing external authority")
            self.db.execute("CREATE TABLE authority(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
            self.db.execute("INSERT INTO authority VALUES(1,?)", (canonical(asdict(state)),))
            self.db.execute("CREATE TABLE receipts(attempt TEXT PRIMARY KEY, generation INTEGER, seal TEXT)")
        return state

    def _read(self) -> State:
        row = self.db.execute("SELECT body FROM authority WHERE id=1").fetchone()
        if row is None or type(row[0]) is not str:
            raise PermissionError("Absent authority")
        data = json.loads(row[0])
        if fingerprint(data) != self.witness() or canonical(data) != row[0]:
            raise PermissionError("Unwitnessed or stale authority")
        return State(data["generation"], Lease(**data["active"]) if data["active"] else None,
                     Lease(**data["draining"]) if data["draining"] else None, tuple(data["retired"]))

    def _write(self, state: State) -> State:
        self.db.execute("UPDATE authority SET body=? WHERE id=1", (canonical(asdict(state)),))
        return state

    def _live(self, lease: Lease) -> bool:
        now = self.now()
        return type(now) is int and 0 <= now < lease.expires

    def grant(self, expected: State, lease: Lease) -> State:
        """Caller supplies a fresh authorization, including on rollback."""
        with self._transaction():
            state = self._read()
            if (state.seal != expected.seal or state.active or state.draining
                    or lease.model in state.retired or not self._live(lease)):
                raise PermissionError("Ineligible candidate or drain incomplete")
            return self._write(State(state.generation+1, lease, None, state.retired))

    def stop(self, expected: State, *, terminal: bool) -> State:
        """Persist the barrier before requesting cancellation, purge or substitution."""
        with self._transaction():
            state = self._read()
            if state.seal != expected.seal or not state.active or type(terminal) is not bool:
                raise PermissionError("Stale stop")
            retired = state.retired + ((state.active.model,) if terminal else ())
            return self._write(State(state.generation+1, None, state.active, retired))

    def drained(self, expected: State, *, confirmed: Callable[[State], bool]) -> State:
        """A missing or failed independent host-drain receipt keeps the gate shut."""
        with self._transaction():
            state = self._read()
            if state.seal != expected.seal or not state.draining or confirmed(state) is not True:
                raise PermissionError("Unconfirmed drain")
            return self._write(State(state.generation+1, None, None, state.retired))

    def _check(self, expected: State, model: str, recipe: str, scope: str,
               resources: Callable[[str, str], bool]) -> None:
        state = self._read()
        lease = state.active
        if (not lease or state.seal != expected.seal
                or (lease.model, lease.recipe, lease.scope) != (model, recipe, scope)
                or resources(model, recipe) is not True or not self._live(lease)):
            raise PermissionError("Unavailable or obsolete candidate")

    def guard(self, expected: State, scope: str, resources: Callable[[str, str], bool]
              ) -> Callable[[str, str], bool]:
        """Compatible with #325 resource_check; a read is not a publication permit."""
        def check(model: str, recipe: str) -> bool:
            try:
                with self._transaction():
                    self._check(expected, model, recipe, scope, resources)
                return True
            except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, RuntimeError):
                return False
        return check

    def record(self, expected: State, scope: str, attempt: str, result: str, *,
               resources: Callable[[str, str], bool]) -> None:
        """Insert a local receipt, deduplicated only in the current database."""
        lease = expected.active
        if not lease or not _digest(attempt) or not _digest(result):
            raise ValueError("Invalid publication identity")
        with self._transaction():
            self._check(expected, lease.model, lease.recipe, scope, resources)
            self.db.execute("INSERT INTO receipts VALUES(?,?,?)",
                            (attempt, expected.generation, fingerprint([expected.seal, attempt, result])))
