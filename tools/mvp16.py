"""Disposable local R3 experiment. Trusted host supplies identity and clock."""

from contextlib import contextmanager, closing
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
from time import monotonic, time
from uuid import uuid4

from tools.mvp16_media import isolated, valid_receipt


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value) -> str:
    return sha256(canonical(value).encode()).hexdigest()


@contextmanager
def journal(directory: Path):
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise PermissionError
    path = directory / "generated-r2.sqlite"
    with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise PermissionError
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.executescript("""
            PRAGMA secure_delete=ON;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS jobs(
              id TEXT PRIMARY KEY, owner TEXT, video TEXT, recipe TEXT, n INTEGER,
              expires REAL, deadline REAL, revision INTEGER, attempt TEXT,
              withdrawn INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS parts(
              job TEXT, pos INTEGER, data TEXT, digest TEXT, PRIMARY KEY(job,pos));
            CREATE TABLE IF NOT EXISTS reviews(
              job TEXT, pos INTEGER, event INTEGER, verdict TEXT, PRIMARY KEY(job,pos,event));
        """)
        cleanup(db)
        yield db


def cleanup(db, revoke=None) -> None:
    db.execute("BEGIN IMMEDIATE")
    with db:
        db.execute("UPDATE jobs SET withdrawn=1 WHERE expires<=? OR deadline<=? OR (id=? AND owner=?)",
                   (time(), monotonic(), *(revoke or (None, None))))
        for table in ("reviews", "parts"):
            db.execute(f"DELETE FROM {table} WHERE job IN (SELECT id FROM jobs WHERE withdrawn)")


@lru_cache(maxsize=2)
def _agenda_suffix(n: int) -> bytes:
    # Only public, fixed schedule bytes. Never cache job metadata or grants.
    agenda = [[i//256, i, str(i*40_000_000)] for i in range(n)]
    return b"," + canonical(agenda).encode() + b"]"


def identity(owner, video, recipe, n, revision):
    if type(n) is not int or n not in (600, 1500):
        raise ValueError("Invalid generated frame count")
    # Same canonical array as before, including the final nested agenda.
    prefix = canonical(["generated-square-v2", owner, video, recipe, revision])
    digest = sha256(prefix[:-1].encode())
    digest.update(_agenda_suffix(n))
    return digest.hexdigest()


def grant(db, owner: str, video: str, recipe: str, n: int, expires: float, *, revision=0) -> str:
    if (type(revision) is not int or revision < 0 or not owner or n not in (600, 1500) or not math.isfinite(expires)
            or not time() < expires <= time() + 300):
        raise ValueError("Invalid generated grant")
    key = identity(owner, video, recipe, n, revision)
    db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,?,NULL,0)",
               (key, owner, video, recipe, n, expires, monotonic()+expires-time(), revision))
    check(db, key, owner)
    return key


def check(db, key, owner, attempt=None):
    row = db.execute("SELECT video,recipe,n,expires,deadline,revision,attempt FROM jobs "
                     "WHERE id=? AND owner=? AND NOT withdrawn",
                     (key, owner)).fetchone()
    if (not row or time() >= row[3] or monotonic() >= row[4]
            or (attempt is not None and row[6] != attempt)
            or identity(owner, *row[:3], row[5]) != key):
        raise PermissionError
    return row[:3]


def _check_clock(part: dict, pos: int, n: int, video: str) -> None:
    mapping = part["map"]
    clocks = part.get("clocks")
    size = min(256, n - pos)
    if (type(pos) is not int or pos not in range(0, n, 256)
            or type(mapping.get("first")) is not int or mapping["first"] != pos
            or mapping.get("original") != video or len(mapping["pts"]) != size
            or type(clocks) is not list or len(clocks) != size):
        raise ValueError("Invalid checkpoint agenda")
    for i, row in enumerate(clocks):
        if (type(row) is not list or len(row) != 3 or any(type(x) is not int for x in row)
                or mapping["pts"][i] != str((pos + i) * 40_000_000)):
            raise ValueError("Invalid checkpoint clock")
        tick, num, den = row
        if min(num, den) <= 0 or tick * num * 25 != i * den:
            raise ValueError("Invalid checkpoint PTS")


def read(db, key, owner, pos):
    video, _, n = check(db, key, owner)
    row = db.execute("SELECT data,digest FROM parts WHERE job=? AND pos=?", (key, pos)).fetchone()
    if not row:
        return None
    part = json.loads(row[0])
    if fingerprint([key, pos, part]) != row[1]:
        raise ValueError("Corrupt checkpoint")
    if not valid_receipt(part.get("transport"), part.get("map")):
        raise ValueError("Unverified old checkpoint; use a fresh disposable journal")
    _check_clock(part, pos, n, video)
    check(db, key, owner)
    return part


def review(db, key, owner, pos, event, verdict, *, first_only=False):
    db.execute("BEGIN IMMEDIATE")
    with db:
        part = read(db, key, owner, pos)
        if (not part or type(event) is not int or not 0 <= event < len(part["events"])
                or verdict not in ("confirm", "reject", "uncertain")):
            raise ValueError("Unknown event or verdict")
        if first_only:
            previous = db.execute("SELECT verdict FROM reviews WHERE job=? AND pos=? AND event=?",
                                  (key, pos, event)).fetchone()
            if previous and previous != (verdict,):
                raise ValueError("Decision already recorded")
        db.execute("INSERT OR REPLACE INTO reviews VALUES(?,?,?,?)", (key, pos, event, verdict))
        check(db, key, owner)


def history(db, key, owner):
    _, _, n = check(db, key, owner)
    parts = [read(db, key, owner, i) for i in range(0, n, 256)]
    if None in parts and any(parts[parts.index(None):]):
        raise ValueError("Noncontiguous prefix")
    reviews = db.execute("SELECT pos,event,verdict FROM reviews WHERE job=? ORDER BY pos,event",
                         (key,)).fetchall()
    check(db, key, owner)
    return parts, reviews


def snapshot(db, key, owner, *, play=None, authorize=None):
    """Local generated-only view model. Reconstruct only the requested event window."""
    parts, reviews = history(db, key, owner)
    video, _, count = check(db, key, owner)
    ready = [part for part in parts if part]
    events = [event for part in ready for event in part["events"]]
    view = dict(id=key[:12], source="generated", camera="off", permission="valid",
                state="complete" if all(parts) else "paused", total=count,
                processed=sum(len(p["clocks"]) for p in ready), lost=sum(p["lost"] for p in ready),
                events=[{k: e[k] for k in ("action", "frame", "end", "first") if k in e} for e in events])
    decisions = {(pos, i): v for pos, i, v in reviews}
    for event, verdict in zip(view["events"], (decisions.get((p["map"]["first"], i))
            for p in ready for i in range(len(p["events"]))), strict=True):
        event["verdict"] = verdict
    if play is not None:
        if type(play) is not int or not 0 <= play < len(events):
            raise ValueError("Invalid event")
        event = events[play]
        import cv2
        from tools.studio_local import jpeg
        frames = []
        with isolated(count, timeout=15) as (proc, stream):
            for mapping, pixels in stream:
                if authorize:
                    authorize()
                pos = mapping["first"]
                if not pos <= event["frame"] < pos+len(mapping["pts"]):
                    proc.stdin.write(b"s")
                    proc.stdin.flush()
                    continue
                if video != mapping["original"] or mapping != ready[pos//256]["map"]:
                    raise ValueError("Playback identity mismatch")
                for i, (_, image) in enumerate(pixels):
                    if authorize:
                        authorize()
                    if event.get("first", event["frame"])-12 <= pos+i <= event["end"]+12:
                        check(db, key, owner)
                        if pos+i == event["frame"] and jpeg(image) != event["image"]:
                            raise ValueError("Confirmation mismatch")
                        # Verify the original first; Player projects the square onto a 640px viewBox.
                        square = cv2.copyMakeBorder(image, 0, 0, 70, 70, cv2.BORDER_CONSTANT)
                        frame = dict(index=pos+i, pts=mapping["pts"][i], jpeg=jpeg(square), boxes=[])
                        if "timeline" in ready[pos//256]:
                            frame.update(ready[pos//256]["timeline"][i])
                        frames.append(frame)
                if pixels.finish() != ready[pos//256]["transport"]:
                    raise ValueError("Playback transport changed")
                break
        view["playback"] = dict(frames=frames, count=len(frames), step=40, profile="V4",
                                mode="Dibujo generado · segmento verificado")
    check(db, key, owner)
    return view


def run(db, key, owner, worker, pause=lambda: False, *, resume_revision=None, progress=None,
        permit=None, attempt_id=None):
    """Only pause at verified EOF. Interrupted partial windows are never reused."""
    video, recipe, n = check(db, key, owner)
    if worker.recipe != recipe:
        raise ValueError("Changed analysis")
    attempt = attempt_id or str(uuid4())
    if permit:
        permit()
    db.execute("BEGIN IMMEDIATE")
    with db:
        history(db, key, owner)
        previous, revision = db.execute("SELECT attempt,revision FROM jobs WHERE id=?", (key,)).fetchone()
        if previous is not None:
            if type(resume_revision) is not int or resume_revision != revision:
                raise PermissionError("Explicit current resume grant required")
        elif resume_revision is not None:
            raise PermissionError("No previous attempt")
        db.execute("UPDATE jobs SET attempt=? WHERE id=?", (attempt, key))

    def authorize():
        if permit:
            permit()
        check(db, key, owner, attempt)

    with isolated(n) as (proc, stream):
        for mapping, frames in stream:
            authorize()
            pos = mapping["first"]
            if mapping["original"] != video:
                raise ValueError("Changed drawing")
            part = read(db, key, owner, pos)
            if part is not None:
                if part["map"] != mapping:
                    raise ValueError("Changed derivative")
                proc.stdin.write(b"s")
                proc.stdin.flush()
                continue
            if pause():
                return
            part = worker.segment(mapping, frames, authorize)
            authorize()
            if canonical(part["map"]) != canonical(mapping):
                raise ValueError("Unbound checkpoint")
            if "transport" in part:
                raise ValueError("Worker cannot supply decoder proof")
            part["transport"] = frames.finish()
            native = frames.verified_clocks()
            # Lightweight workers can omit the field. A supplied ledger must
            # preserve the actual representation, even for equivalent times.
            part.setdefault("clocks", native)
            _check_clock(part, pos, n, video)
            if part["clocks"] != native:
                raise ValueError("Worker clock differs from decoder")
            db.execute("BEGIN IMMEDIATE")
            with db:
                authorize()
                db.execute("INSERT OR IGNORE INTO parts VALUES(?,?,?,?)",
                           (key, pos, canonical(part), fingerprint([key, pos, part])))
                if read(db, key, owner, pos) != part:
                    raise ValueError("Conflicting replay")
                authorize()
            if progress:
                authorize()
                progress(key, attempt, revision, pos+len(mapping["pts"]))
            if pause():
                return
