"""Local generated analyses only. Commit the evidence before posting any event."""

from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time


@contextmanager
def database(path: Path):
    if path.is_symlink():
        raise ValueError("Invalid archive")
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute("PRAGMA max_page_count=32768")
        db.execute("CREATE TABLE IF NOT EXISTS drawings(id TEXT PRIMARY KEY, payload BLOB NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, drawing TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, drawing TEXT, summary TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS runs_by_drawing ON runs(drawing)")
        yield db


def expire(path: Path, retention: int, revoke: str | None = None) -> None:
    """Logical deletion of generated material only; never modify the review ledger."""
    if not path.exists():
        return
    with database(path) as db:
        db.execute("DELETE FROM runs WHERE json_extract(summary,'$.created') <= ? OR drawing=?",
                   (time.time()-retention, revoke))
        db.execute("DELETE FROM events WHERE NOT EXISTS (SELECT 1 FROM runs WHERE drawing=events.drawing)")
        db.execute("DELETE FROM drawings WHERE NOT EXISTS (SELECT 1 FROM runs WHERE drawing=drawings.id)")


def save(path: Path, live: dict, base: str, events: list, seconds: float) -> int:
    data = dict(base=base, model=live["model"], profile=live["profile"], rows=live["rows"],
                sources=live.get("sources"), events=[e.event_id for e in events])
    raw = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    key = sha256(raw).hexdigest()
    summary = dict(created=time.time(), count=len(live["rows"]), seconds=seconds, key=key,
                   events=data["events"], model=data["model"], base=base, delivered=False,
                   cpu=live["cpu"], peak=live.get("peak_bytes"), stages=live["stages"], load=live["load"])
    with database(path) as db:
        db.execute("INSERT OR IGNORE INTO drawings VALUES(?,?)", (key, raw))
        for event in events:
            db.execute("INSERT OR IGNORE INTO events VALUES(?,?)", (event.event_id, key))
            if db.execute("SELECT drawing FROM events WHERE id=?", (event.event_id,)).fetchone() != (key,):
                raise ValueError("Conflicting generated evidence")
        return db.execute("INSERT INTO runs(drawing,summary) VALUES(?,?)",
                          (key, json.dumps(summary, allow_nan=False))).lastrowid


def complete(path: Path, run: int) -> None:
    with database(path) as db:
        row = json.loads(db.execute("SELECT summary FROM runs WHERE id=?", (run,)).fetchone()[0])
        db.execute("UPDATE runs SET summary=? WHERE id=?", (json.dumps(dict(row, delivered=True)), run))


def pending(path: Path, run: int, key: str) -> dict | None:
    with database(path) as db:
        result = db.execute("SELECT summary FROM runs WHERE id=? AND drawing=?", (run, key)).fetchone()
        if not result or json.loads(result[0])["delivered"]:
            return None
    return load(path, key, False)


def history(path: Path, before: int) -> dict:
    with database(path) as db:
        runs = [dict(json.loads(summary), id=i) for i, summary in db.execute(
            "SELECT id,summary FROM runs WHERE id<? ORDER BY id DESC LIMIT 50", (before,))]
        total, unique = db.execute("SELECT COUNT(*),COUNT(DISTINCT drawing) FROM runs").fetchone()
        return dict(total=total, unique=unique, runs=runs, storage=path.stat().st_size)


def load(path: Path, key: str, event: bool) -> dict | None:
    with database(path) as db:
        if event:
            found = db.execute("SELECT drawing FROM events WHERE id=?", (key,)).fetchone()
            if not found:
                return None
            key = found[0]
        result = db.execute("SELECT payload FROM drawings WHERE id=?", (key,)).fetchone()
        if not result or sha256(result[0]).hexdigest() != key:
            return None
        return json.loads(result[0])
