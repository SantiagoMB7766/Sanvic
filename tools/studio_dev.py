"""Offline PROP-M-STUDIO-DEV r1 rehearsal. No HTTP routes or real media reader."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from hashlib import sha256
import hmac
import re
import sqlite3
from threading import RLock
import time

from sanvic.action_demo import digest
from sanvic.action_events import ActionEvent
from sanvic.alerts import ReviewRequest
from sanvic.backend.auth import Authenticator
from sanvic.backend.config import Settings
from sanvic.backend.storage import Repository, StoredAlert
from sanvic.temporal import Interval


@dataclass(frozen=True)
class Replay:
    """One historical closure, original clock and externally pinned provenance."""

    events: tuple[ActionEvent, ...]
    ledger_sha256: str
    map_sha256: str
    frames: tuple[tuple[int, str], ...]  # absolute PTS, digest of the evidence bytes
    covered: tuple[Interval, ...]
    clip_sha256: str

    def closure(self) -> ActionEvent:
        if len(self.events) != 1:
            raise ValueError("Expected one unambiguous closure")
        event = self.events[0]
        start, end = int(event.start_ns), int(event.end_ns)
        previous = -1
        for pts, seal in self.frames:
            if (type(pts) is not int or not previous < pts < int(event.duration_ns)
                    or not re.fullmatch("[0-9a-f]{64}", seal)):
                raise ValueError("Invalid evidence agenda")
            previous = pts
        if not {start, int(event.confirmation_ns), int(event.last_admitted_ns), end} <= dict(self.frames).keys():
            raise ValueError("Missing action boundary")
        if not all(re.fullmatch("[0-9a-f]{64}", s)
                   for s in (self.ledger_sha256, self.map_sha256, self.clip_sha256)):
            raise ValueError("Missing provenance")
        cursor = start
        previous = -1
        for span in self.covered:
            if span.start_ns < previous or span.end_ns > int(event.duration_ns):
                raise ValueError("Invalid coverage")
            previous = span.end_ns
            if span.start_ns <= cursor < span.end_ns:
                cursor = span.end_ns
        if cursor < end:
            raise ValueError("Unsupported closure")
        return event

    @property
    def seal(self) -> str:
        # event_id alone does not bind context, confirmation, last PTS or duration.
        return digest(["studio-dev-bound-r1", self.closure().model_dump(), self.clip_sha256, self.ledger_sha256,
                       self.map_sha256, self.frames, [(i.start_ns, i.end_ns) for i in self.covered]])


@dataclass(frozen=True)
class Artifacts:
    """Immutable fabricated inputs. The custody MAC is independent of the grant."""
    clip: bytes = field(repr=False)
    time_map: bytes = field(repr=False)
    profile: bytes = field(repr=False)
    ledger: bytes = field(repr=False)
    mac: bytes = field(repr=False)

    def verify(self, replay: Replay, key: bytes) -> None:
        event = replay.closure()
        if (type(key) is not bytes or len(key) < 32 or type(self.mac) is not bytes
                or not hmac.compare_digest(self.mac, hmac.digest(key, replay.seal.encode("ascii"), "sha256"))):
            raise PermissionError("Unauthenticated historical binding")
        for content, expected in ((self.clip, replay.clip_sha256), (self.time_map, replay.map_sha256),
                                  (self.profile, event.profile_sha256), (self.ledger, replay.ledger_sha256)):
            if type(content) is not bytes or not content or sha256(content).hexdigest() != expected:
                raise PermissionError("Historical artifact mismatch")


@dataclass(frozen=True)
class Grant:
    principal: str
    clip: str
    context: str
    seal: str
    expires_ns: int
    show_video: bool = False
    show_prediction: bool = False
    persist: bool = False


class Registry:
    """In-process test authority. All replacements and withdrawals share the commit lock."""

    def __init__(self) -> None:
        self.lock = RLock()
        self._grants: dict[tuple[str, str, str], Grant] = {}

    def update(self, key: tuple[str, str, str], grant: Grant | None) -> None:
        with self.lock:
            if grant is None:
                self._grants.pop(key, None)
            else:
                self._grants[key] = grant

    def resolve(self, principal: str, clip: str, context: str) -> Grant | None:
        with self.lock:
            return self._grants.get((principal, clip, context))


class _DeniedAtCommit(Exception):
    """PermissionError is an OSError, which storage translates to a disk failure."""


class ReplayRepository(Repository):
    """Re-use the backend transaction; fence only this lab's final commit."""

    def __init__(self, settings: Settings, registry: Registry) -> None:
        super().__init__(settings)
        self.registry = registry
        self._check: ContextVar[Callable[[], None] | None] = ContextVar("check", default=None)

    @contextmanager
    def guarded(self, check: Callable[[], None]) -> Iterator[None]:
        marker = self._check.set(check)
        try:
            yield
        except _DeniedAtCommit:
            raise PermissionError("Replay unavailable") from None
        finally:
            self._check.reset(marker)

    @contextmanager
    def _transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        # Acquire after SQLite's queue/SQL, keep through commit or rollback.
        # An exception at this point rolls back the provisional audit row too.
        with ExitStack() as fence, super()._transaction(write=write) as db:
            yield db
            check = self._check.get()
            if write and check is not None:
                fence.enter_context(self.registry.lock)
                try:
                    check()
                except PermissionError:
                    raise _DeniedAtCommit from None


@dataclass(frozen=True)
class Rehearsal:
    """Only for an isolated repository and a trusted, live test registry."""

    repo: ReplayRepository
    auth: Authenticator
    artifacts: Callable[[str, str], Artifacts]
    custody_key: bytes = field(repr=False)
    read: Callable[[str, str, int], bytes]
    audit: Callable[[str, bool], None]
    clock: Callable[[], int] = time.time_ns

    def _require(self, token: str, replay: Replay, *, write: bool) -> str:
        event = replay.closure()
        user = self.auth.authenticate(token)
        if user is not None and user.role == "reviewer":
            key = user.principal, event.clip_id, event.context_id
            grant = self.repo.registry.resolve(*key)
            if (grant is not None and (grant.principal, grant.clip, grant.context) == key
                    and grant.seal == replay.seal and grant.show_video is True and grant.show_prediction is True
                    and (not write or grant.persist is True)
                    and type(grant.expires_ns) is int and self.clock() < grant.expires_ns):
                return user.principal
        raise PermissionError("Replay unavailable")

    def _verify(self, replay: Replay) -> None:
        event = replay.closure()
        self.artifacts(event.clip_id, event.context_id).verify(replay, self.custody_key)

    def admit(self, writer: str, token: str, replay: Replay) -> tuple[StoredAlert, bool]:
        """The producer must also have a valid ingest credential."""
        self._require_writer(writer)
        event = replay.closure()
        self._require(token, replay, write=True)
        self._verify(replay)
        self._read_frame(replay, int(event.confirmation_ns))

        def check() -> None:
            self._require_writer(writer)
            self._require(token, replay, write=True)

        check()
        with self.repo.guarded(check):
            return self.repo.submit(event)

    def _require_writer(self, token: str) -> None:
        user = self.auth.authenticate(token)
        if user is None or user.role != "ingest":
            raise PermissionError("Producer unavailable")

    def _evidence(self, replay: Replay, alert_id: str, pts: int) -> bytes:
        event = replay.closure()
        if self.repo.get(alert_id, actions=True).alert.event != event:
            raise PermissionError("Unbound evidence")
        return self._read_frame(replay, pts)

    def _read_frame(self, replay: Replay, pts: int) -> bytes:
        event = replay.closure()
        if type(pts) is not int or not int(event.start_ns) <= pts <= int(event.end_ns):
            raise PermissionError("Outside scope")
        expected = dict(replay.frames).get(pts)
        if expected is None:
            raise PermissionError("Unknown PTS")
        data = self.read(event.clip_id, event.context_id, pts)
        if type(data) is not bytes or not data or sha256(data).hexdigest() != expected:
            raise PermissionError("Evidence mismatch")
        return data

    def frame(self, token: str, replay: Replay, alert_id: str, pts: int, *,
              byte_range: tuple[int, int] | None = None) -> bytes:
        """One authenticated frame or half-open byte range per request."""
        allowed = False
        try:
            self._require(token, replay, write=False)
            self._verify(replay)
            data = self._evidence(replay, alert_id, pts)
            if byte_range is not None:
                if (type(byte_range) is not tuple or len(byte_range) != 2
                        or any(type(i) is not int for i in byte_range)
                        or not 0 <= byte_range[0] < byte_range[1] <= len(data)):
                    raise PermissionError("Invalid evidence range")
                data = data[slice(*byte_range)]
            with self.repo.registry.lock:
                self._require(token, replay, write=False)
                allowed = True
                return data
        finally:
            self.audit(alert_id if re.fullmatch("[0-9a-f]{32}", alert_id) else "", allowed)

    def review(self, token: str, replay: Replay, request: ReviewRequest) -> StoredAlert:
        # A previous successful view is not a permanent capability. Recheck
        # availability and current authorization before the repository call.
        def check() -> None:
            if self._require(token, replay, write=True) != request.audit_ref:
                raise PermissionError("Wrong reviewer")

        check()
        self._verify(replay)
        self._evidence(replay, request.alert_id, int(replay.closure().confirmation_ns))
        check()
        with self.repo.guarded(check):
            return self.repo.review(request, actions=True)
