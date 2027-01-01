"""Private, assisted review of projections. No physical labels or model writes."""

from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, field
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3
from time import time_ns

from tools.visual_delivery import Witness


_CHOICES = ("consistent", "inspect", "uncertain")
_LIMIT = 8192


class StaleReview(ValueError):
    """The displayed revision no longer describes the selected frame."""


def _check(ok):
    if not ok:
        raise ValueError("Invalid assisted review")


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


@dataclass(frozen=True, slots=True)
class ReviewAudit:
    """One trusted, dedicated local file per reviewer and witness.

    Keep the key and latest receipt separately. The authenticated chain
    alone cannot distinguish a complete rollback to an older valid file.
    Custody serializes withdrawal with commit and controls retention.
    """

    path: Path
    key: bytes = field(repr=False)
    permitted: Callable[[], bool]

    def _gate(self, allowed):
        if allowed() is not True or self.permitted() is not True or allowed() is not True:
            raise PermissionError("Review storage unavailable")

    def __post_init__(self):
        _check(self.path.is_absolute() and not self.path.anchor.startswith(chr(92)*2)
               and type(self.key) is bytes and len(self.key) == 32 and callable(self.permitted))

    def _tag(self, data):
        return hmac.digest(self.key, _encode(data), "sha256").hex()

    def _origin(self, reviewer, witness):
        _check(type(witness) is Witness and type(reviewer) is str and reviewer)
        return self._tag(["assisted-review/v1", reviewer, asdict(witness)])

    @contextmanager
    def _open(self, write, allowed):
        self._gate(allowed)
        _check(self.path.is_file() and not self.path.is_symlink() and self.path.stat().st_size <= 16*1024**2)
        uri = self.path.as_uri() + ("?mode=rw" if write else "?mode=ro")
        with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            _check(db.execute("PRAGMA journal_mode").fetchone() == ("delete",))
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db
                self._gate(allowed)

    def provision(self, reviewer: str, witness: Witness, *, allowed: Callable[[], bool]) -> None:
        """Create once in a private directory. Never reset a missing log on read."""
        self._gate(allowed)
        origin = self._origin(reviewer, witness)
        self.path.touch(mode=0o600, exist_ok=False)
        with self._open(True, allowed) as db:
            db.execute("CREATE TABLE history (seq INTEGER PRIMARY KEY, frame INTEGER, pts INTEGER, "
                       "basis TEXT, choice TEXT, recorded_ns INTEGER, receipt TEXT)")
            db.execute("CREATE TABLE tip (id INTEGER PRIMARY KEY CHECK(id=1), seal TEXT)")
            db.execute("INSERT INTO tip VALUES (1, ?)", (origin,))

    def _read(self, db, binding):
        previous = self._origin(binding.reviewer, binding.witness)
        latest, rows = {}, []
        for row in db.execute("SELECT seq, frame, pts, basis, choice, recorded_ns, receipt "
                              "FROM history ORDER BY seq LIMIT 8193"):
            seq, index, pts, basis, choice, recorded, receipt = row
            _check(seq == len(rows)+1 <= _LIMIT and type(index) is int
                   and 0 <= index < len(binding.profile.native_pts)
                   and pts == binding.profile.native_pts[index] and choice in _CHOICES
                   and type(recorded) is int and recorded > 0 and type(basis) is str
                   and self._tag([previous, *row[:-1]]) == receipt)
            previous = receipt
            version = latest[index]["revision"]+1 if index in latest else 1
            latest[index] = dict(revision=version, choice=choice, basis=basis, receipt=receipt)
            rows.append(dict(index=index, pts=pts, recorded_ns=recorded, **latest[index]))
        _check(db.execute("SELECT id, seal FROM tip LIMIT 2").fetchall() == [(1, previous)])
        return latest, rows, previous

    def history(self, binding, *, allowed: Callable[[], bool]) -> list[dict]:
        """Chronological custody export. Never send this table to the browser."""
        with self._open(False, allowed) as db:
            return self._read(db, binding)[1]

    def _view(self, binding, frame, latest):
        origin = self._origin(binding.reviewer, binding.witness)
        basis = hashlib.sha256(_encode(frame)).hexdigest()
        prior = latest.get(frame["index"], {})
        stamp = self._tag(["view", origin, basis, prior.get("receipt")])
        return dict(stamp=stamp, revision=prior.get("revision", 0),
                    choice=prior.get("choice") if prior.get("basis") == basis else None)

    def annotate(self, binding, page, allowed):
        with self._open(False, allowed) as db:
            latest, _, _ = self._read(db, binding)
            for frame in page["frames"]:
                frame["assisted"] = self._view(binding, frame, latest)

    def save(self, binding, command, allowed):
        self._gate(allowed)
        _check(type(command) is dict and command.keys() == {"index", "stamp", "choice"})
        index, stamp, choice = command["index"], command["stamp"], command["choice"]
        _check(type(index) is int and 0 <= index < len(binding.profile.native_pts)
               and type(stamp) is str and re.fullmatch("[0-9a-f]{64}", stamp) and choice in _CHOICES)
        page = binding.page(index//32*32, allowed)
        frame = page["frames"][index % 32]
        frame.pop("assisted")
        _check(frame["index"] == index)
        with self._open(True, allowed) as db:
            latest, rows, tip = self._read(db, binding)
            current = self._view(binding, frame, latest)
            if not hmac.compare_digest(stamp, current["stamp"]):
                raise StaleReview
            if current["choice"] == choice:
                return current
            _check(len(rows) < _LIMIT)
            basis = hashlib.sha256(_encode(frame)).hexdigest()
            row = (len(rows)+1, index, binding.profile.native_pts[index], basis, choice, time_ns())
            receipt = self._tag([tip, *row])
            db.execute("INSERT INTO history VALUES(?,?,?,?,?,?,?)", (*row, receipt))
            db.execute("UPDATE tip SET seal=? WHERE id=1", (receipt,))
            updated, _, head = self._read(db, binding)
            _check(head == receipt)
            return self._view(binding, frame, updated)
