"""Opt-in local host for the generated CPU experiment. No client paths or media."""

import asyncio
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep, time
from uuid import UUID, uuid4

from tools import mvp16


def verify_package(adapter: Path) -> None:
    """The custodian supplies three independently pinned digests outside HTTP."""
    expected = os.environ.get("SANVIC_LAB_PACKAGE", "").split(":")
    paths = (adapter, adapter.parent / "fuente/motion.py", adapter.with_name("head-flowbase_strict.npz"))
    if len(expected) != len(paths) or any(
        p.is_symlink() or not p.is_file() or sha256(p.read_bytes()).hexdigest() != digest
        for p, digest in zip(paths, expected, strict=True)
    ):
        raise ValueError("Check the trusted V4 bundle and SANVIC_LAB_PACKAGE")


def boot_id() -> str:
    if sys.platform == "darwin":
        value = subprocess.check_output(
            ["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], text=True, timeout=3)
    else:
        value = Path("/proc/sys/kernel/random/boot_id").read_text()
    return str(UUID(value.strip()))


def permit_path(directory, key):
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid local grant")
    return directory / ("permit-" + key)


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def initialize(db, boot: str, directory: Path) -> None:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS session(boot TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS grants(
            nonce TEXT PRIMARY KEY, owner TEXT, created REAL, job TEXT UNIQUE);
    """)
    db.execute("BEGIN IMMEDIATE")
    with db:
        if db.execute("SELECT boot FROM session").fetchall() != [(boot,)]:
            db.execute("UPDATE jobs SET withdrawn=1")
            db.execute("DELETE FROM session")
            db.execute("INSERT INTO session VALUES(?)", (boot,))
        for key, in db.execute("SELECT id FROM jobs WHERE NOT withdrawn").fetchall():
            path = permit_path(directory, key)
            if path.is_symlink() or not path.is_file():
                db.execute("UPDATE jobs SET withdrawn=1 WHERE id=?", (key,))
    purge(db, directory)


def purge(db, directory) -> None:
    mvp16.cleanup(db)
    # Keep spent request IDs only for the lifetime of the short grant.
    db.execute("DELETE FROM grants WHERE created<=? AND NOT EXISTS "
               "(SELECT 1 FROM jobs WHERE id=grants.job AND NOT withdrawn)", (time()-300,))
    db.execute("DELETE FROM jobs WHERE withdrawn AND NOT EXISTS "
               "(SELECT 1 FROM grants WHERE job=jobs.id)")
    live = {k for k, in db.execute("SELECT id FROM jobs WHERE NOT withdrawn")}
    for path in directory.glob("permit-*"):
        if re.fullmatch("permit-[0-9a-f]{64}", path.name) and path.name[7:] not in live:
            path.unlink(missing_ok=True)


def event_at(db, key, owner, index):
    if type(index) is not int or index < 0:
        raise ValueError
    for part in mvp16.history(db, key, owner)[0]:
        if not part:
            break
        if index < len(part["events"]):
            return part["map"]["first"], index
        index -= len(part["events"])
    raise ValueError


@dataclass
class Attempt:
    owner: str
    credential: str
    key: str | None
    count: int
    id: str
    started: float
    paused: bool = False
    cancelled: bool = False
    task: asyncio.Task | None = None
    preview: dict | None = None


def signature(token):
    return sha256(token.encode()).hexdigest()


def child() -> None:
    """Run in a dedicated process group. Only the parent has the bearer credential."""
    parent = os.getppid()

    def watch():
        while os.getppid() == parent and parent != 1:
            sleep(.25)
        os.killpg(os.getpid(), signal.SIGKILL)

    if os.getpgrp() != os.getpid():
        raise RuntimeError("Dedicated session required")
    Thread(target=watch, daemon=True).start()
    args = json.loads(sys.stdin.readline())
    verify_package(Path(args["adapter"]))
    from tools.mvp16_worker import Worker
    from tools.mvp16_media import isolated

    def ask(*message):
        print(json.dumps(message), flush=True)
        return json.loads(sys.stdin.readline())

    owner, count = args["owner"], args["count"]
    worker = Worker(Path(args["weights"]), Path(args["adapter"]), args["model"])
    key = args["key"]
    progressive = args["progressive"]
    if progressive:
        from tools.studio_progress import IDENTITY
        worker.recipe = mvp16.fingerprint([worker.recipe, IDENTITY])
    if key is None:
        if progressive:
            video = IDENTITY
        else:
            with isolated(count) as (_, stream):
                video = next(stream)[0]["original"]
        key = ask("grant", video, worker.recipe)
    with mvp16.journal(Path(args["directory"])) as db:
        mvp16.run(db, key, owner, worker, pause=lambda: ask("pause"),
                  resume_revision=args["revision"], attempt_id=args["attempt"],
                  permit=lambda: ask("permit"),
                  tabletop_report=(lambda sample: ask("preview", sample)) if progressive else None)


class Jobs:
    """Single ASGI event loop; only the child performs inference."""

    def __init__(self, directory: Path, work: Path, dino, adapter: Path, model: str, idle,
                 *, progressive=False):
        self.directory, self.work = directory, work
        self.dino, self.adapter, self.model = dino, adapter, model
        self.idle = idle
        self.progressive = progressive
        self.slot = directory
        if progressive:
            self.directory = directory / "tabletop-r1"
        self.active = None
        self.failed = set()
        self.paused = set()
        self.revoking = set()
        self.playing = None
        self.db = None

    @asynccontextmanager
    async def lifespan(self):
        import fcntl
        self.slot.mkdir(mode=0o700, exist_ok=True)
        with lease(self.slot, fcntl):
            self.directory.mkdir(mode=0o700, exist_ok=True)
            with mvp16.journal(self.directory) as db:
                initialize(db, boot_id(), self.directory)
                db.execute("PRAGMA busy_timeout=100")
                self.db = db
                timer = asyncio.create_task(self._sweep())
                try:
                    yield
                finally:
                    timer.cancel()
                    with suppress(asyncio.CancelledError):
                        await timer
                    if self.active:
                        self.active.cancelled = True
                        await self.active.task
                    if self.playing:
                        _, stop, reader = self.playing
                        stop.set()
                        await asyncio.gather(reader, return_exceptions=True)
                    self.db = None
                    purge(db, self.directory)

    async def _sweep(self):
        while True:
            await asyncio.sleep(1)
            try:
                for target in self.revoking.copy():
                    if not self.active or self.active.key != target[0]:
                        self._withdraw(target)
                purge(self.db, self.directory)
            except (OSError, sqlite3.OperationalError):
                continue

    def _withdraw(self, target):
        mvp16.cleanup(self.db, target)
        self.paused.discard(target[0])
        self.revoking.discard(target)

    def _live(self, key, owner, attempt=None):
        permit = permit_path(self.directory, key)
        if permit.is_symlink() or not permit.is_file() or (key, owner) in self.revoking:
            raise PermissionError
        return mvp16.check(self.db, key, owner, attempt)

    async def _drive(self, a, proc, valid, revision, created, nonce):
        args = dict(directory=str(self.directory), weights=str(self.dino[1]),
                    adapter=str(self.adapter), model=self.model, count=a.count, key=a.key,
                    attempt=a.id, owner=a.owner, revision=revision, progressive=self.progressive)
        proc.stdin.write((json.dumps(args)+"\n").encode())
        while line := await asyncio.wait_for(proc.stdout.readline(), timeout=45):
            if a.cancelled or not valid() or time() >= created+300:
                raise PermissionError
            message = json.loads(line)
            if message == ["permit"]:
                if self.progressive:
                    self._live(a.key, a.owner)
                reply = True
            elif self.progressive and len(message) == 2 and message[0] == "preview" and a.key:
                # The pipe belongs to this attempt. Never enqueue previews for a slow UI.
                self._live(a.key, a.owner, a.id)
                sample = message[1]
                index = sample["index"]
                if (type(index) is not int or not 0 <= index < a.count
                        or sample["pts"] != str(index*40_000_000) or sample["first"] != index//256*256
                        or (a.preview and index <= a.preview["index"])):
                    raise ValueError("Invalid live preview")
                a.preview = sample
                reply = True
            elif message == ["pause"]:
                reply = a.paused
            elif len(message) == 3 and message[0] == "grant" and a.key is None:
                if self.progressive:
                    from tools.studio_progress import IDENTITY
                    if message[1] != IDENTITY:
                        raise ValueError("Unexpected generated source")
                    verify_package(self.adapter)
                db = self.db
                db.execute("BEGIN IMMEDIATE")
                with db:
                    reply = mvp16.grant(db, a.owner, *message[1:], a.count, created+300,
                                        revision=uuid4().int >> 66)
                    permit_path(self.directory, reply).touch(mode=0o600, exist_ok=False)
                    sync_directory(self.directory)
                    db.execute("UPDATE grants SET job=? WHERE nonce=?", (reply, nonce))
                a.key = reply
            else:
                raise ValueError
            proc.stdin.write((json.dumps(reply)+"\n").encode())
            await proc.stdin.drain()
        if await asyncio.wait_for(proc.wait(), timeout=5) != 0 or not a.key:
            raise RuntimeError

    async def _supervise(self, a, valid, revision, created, nonce):
        try:
            with TemporaryDirectory(dir=self.work) as temp:
                proc = await asyncio.create_subprocess_exec(
                    str(self.dino[0]), "-m", "tools.studio_jobs", start_new_session=True,
                    cwd=Path(__file__).resolve().parents[1], stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                    env=dict(os.environ, TMPDIR=temp, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"))
                task = asyncio.create_task(self._drive(a, proc, valid, revision, created, nonce))
                try:
                    while not task.done():
                        if a.cancelled or not valid() or time() >= created+300 or monotonic()-a.started >= 300:
                            raise PermissionError
                        if a.key:
                            mvp16.check(self.db, a.key, a.owner)
                        await asyncio.wait([task], timeout=.15)
                    await task
                    if a.paused:
                        self.paused.add(a.key)
                finally:
                    task.cancel()
                    with suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGKILL)
                    await asyncio.gather(task, return_exceptions=True)
                    await proc.wait()
        except Exception:
            if not a.cancelled:
                self.failed.add(a.owner)
        finally:
            # Never contend with the child for BEGIN IMMEDIATE while it awaits
            # an IPC permit. Reap first, then purge even if the caller disconnected.
            try:
                if (a.key, a.owner) in self.revoking:
                    self._withdraw((a.key, a.owner))
            finally:
                self.active = None
                self.idle.set()

    def _view(self, owner, token, playback=None):
        db, a = self.db, self.active
        active = None
        if a and a.owner == owner and (a.key, owner) not in self.revoking:
            if signature(token) != a.credential:
                raise PermissionError
            active = dict(id=a.key, attempt=a.id, total=a.count, seconds=monotonic()-a.started,
                          state="pausing" if a.paused else "running" if a.key else "starting")
        jobs = []
        for key, attempt, expires, created in db.execute(
                "SELECT id,attempt,expires,created FROM jobs JOIN grants ON job=id "
                "WHERE jobs.owner=? AND NOT withdrawn ORDER BY created DESC", (owner,)).fetchall():
            if (key, owner) in self.revoking:
                continue
            if self.progressive:
                self._live(key, owner)
            item = mvp16.snapshot(db, key, owner, tabletop=self.progressive)
            if active and active["id"] == key:
                item.update(state=active["state"], attempt=a.id)
                if self.progressive and a.preview and not a.cancelled:
                    self._live(key, owner, a.id)
                    active["preview"] = a.preview
            elif item["state"] != "complete" and key not in self.paused:
                item["state"] = "interrupted"
            item.update(id=key, expires=expires, created=created)
            item.setdefault("attempt", attempt)
            if playback and playback[0] == key:
                # Resume can already own the slot before its child writes SQLite.
                # Compare both identities in this synchronous publication step.
                if playback[1] != attempt or playback[1] != item["attempt"]:
                    raise BlockingIOError
                item["playback"] = playback[2]
            jobs.append(item)
        result = dict(jobs=jobs, active=active, error=owner in self.failed)
        if self.progressive:
            result["progressive"] = True
        return result

    async def command(self, data, owner, token, valid):
        db, a = self.db, self.active
        if db is None or not valid():
            raise PermissionError
        if type(data) is not dict:
            raise ValueError
        op = data.get("op")
        fields = {"list": "", "start": "count nonce", "pause": "attempt", "cancel": "attempt",
                  "resume": "id attempt", "delete": "id attempt", "revoke": "id attempt",
                  "play": "id attempt event", "review": "id attempt event verdict"}
        if type(op) is not str or op not in fields or set(data) != {"op", *fields[op].split()}:
            raise ValueError
        key, attempt = data.get("id"), data.get("attempt")
        playback = None
        if "id" in data:
            if type(key) is not str:
                raise ValueError
            if (key, owner) in self.revoking:
                raise PermissionError
            _, _, count = mvp16.check(db, key, owner)
            if self.progressive and op not in ("delete", "revoke"):
                self._live(key, owner)
            previous, revision, created = db.execute(
                "SELECT attempt,revision,created FROM jobs JOIN grants ON id=job WHERE id=?", (key,)
            ).fetchone()
            if a and a.key == key:
                if signature(token) != a.credential or op not in ("delete", "revoke"):
                    raise BlockingIOError
                previous = a.id
            if previous != attempt:
                raise PermissionError
        if op in ("pause", "cancel"):
            if not a or (owner, signature(token), attempt) != (a.owner, a.credential, a.id):
                raise PermissionError
            if op == "pause":
                a.paused = True
            else:
                a.cancelled = True
                await asyncio.shield(a.task)
        elif op in ("delete", "revoke"):
            self.revoking.add((key, owner))
            if a and a.key == key:
                a.cancelled = True
            if self.playing and self.playing[0] == key:
                self.playing[1].set()
            # This positive grant is independent of the child's SQLite write lock.
            # Its absence also denies recovery after a crash before SQLite cleanup.
            permit_path(self.directory, key).unlink(missing_ok=True)
            sync_directory(self.directory)
            if a and a.key == key:
                await asyncio.shield(a.task)
            else:
                self._withdraw((key, owner))
            if self.playing and self.playing[0] == key:
                await asyncio.shield(asyncio.gather(self.playing[2], return_exceptions=True))
        elif op in ("start", "resume"):
            if not self.idle.is_set():
                raise BlockingIOError
            nonce = data.get("nonce")
            if op == "start":
                count = data["count"]
                if (type(count) is not int or count not in (600, 1500) or (self.progressive and count != 600)
                        or type(nonce) is not str
                        or str(UUID(nonce)) != nonce):
                    raise ValueError
                if db.execute("SELECT count(*) FROM grants").fetchone()[0] >= 8:
                    raise BlockingIOError
                created, revision = time(), None
                db.execute("INSERT INTO grants VALUES(?,?,?,NULL)", (nonce, owner, created))
            elif all(mvp16.history(db, key, owner)[0]):
                raise BlockingIOError
            elif previous is None:
                revision = None
            self.idle.clear()
            self.paused.discard(key)
            self.failed.discard(owner)
            self.active = a = Attempt(owner, signature(token), key, count, str(uuid4()), monotonic())
            a.task = asyncio.create_task(self._supervise(a, valid, revision, created, nonce))
        elif op == "review":
            pos, event = event_at(db, key, owner, data["event"])
            mvp16.review(db, key, owner, pos, event, data["verdict"], first_only=True)
        elif op == "play":
            if not self.idle.is_set():
                raise BlockingIOError
            event_at(db, key, owner, data["event"])
            self.idle.clear()
            stop = Event()
            reader = asyncio.create_task(self._reader(key, owner, data["event"], valid, stop))
            self.playing = key, stop, reader
            try:
                playback = key, attempt, await asyncio.shield(reader)
                if stop.is_set() or (key, owner) in self.revoking:
                    raise PermissionError
                mvp16.check(db, key, owner, attempt)
            except asyncio.CancelledError:
                stop.set()
                await asyncio.shield(asyncio.gather(reader, return_exceptions=True))
                raise
        if not valid():
            raise PermissionError
        return self._view(owner, token, playback)

    async def _reader(self, key, owner, event, valid, stop):
        def authorize():
            if stop.is_set() or not valid():
                raise PermissionError

        try:
            return await asyncio.to_thread(self._play, key, owner, event, authorize)
        finally:
            self.playing = None
            self.idle.set()

    def _play(self, key, owner, event, authorize):
        authorize()
        with mvp16.journal(self.directory) as db:
            return mvp16.snapshot(db, key, owner, play=event, authorize=authorize,
                                  tabletop=self.progressive)["playback"]


@contextmanager
def lease(directory, fcntl):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


if __name__ == "__main__":
    child()
