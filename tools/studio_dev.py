"""Offline PROP-M-STUDIO-DEV r1 rehearsal. No HTTP routes or real media reader."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
import re
import time

from sanvic.action_demo import digest
from sanvic.action_events import ActionEvent
from sanvic.alerts import ReviewRequest
from sanvic.backend.auth import Authenticator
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
        if not all(re.fullmatch("[0-9a-f]{64}", s) for s in (self.ledger_sha256, self.map_sha256)):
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
        return digest(["studio-dev-historical-r1", self.closure().model_dump(), self.ledger_sha256,
                       self.map_sha256, self.frames, [(i.start_ns, i.end_ns) for i in self.covered]])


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


@dataclass(frozen=True)
class Rehearsal:
    """Only for an isolated repository and a trusted, live test registry."""

    repo: Repository
    auth: Authenticator
    resolve: Callable[[str, str, str], Grant | None]
    read: Callable[[str, str, int], bytes]
    audit: Callable[[str, bool], None]
    clock: Callable[[], int] = time.time_ns

    def _require(self, token: str, replay: Replay, *, write: bool) -> str:
        event = replay.closure()
        user = self.auth.authenticate(token)
        if user is not None and user.role == "reviewer":
            key = user.principal, event.clip_id, event.context_id
            grant = self.resolve(*key)
            if (grant is not None and (grant.principal, grant.clip, grant.context) == key
                    and grant.seal == replay.seal and grant.show_video is True and grant.show_prediction is True
                    and (not write or grant.persist is True)
                    and type(grant.expires_ns) is int and self.clock() < grant.expires_ns):
                return user.principal
        raise PermissionError("Replay unavailable")

    def admit(self, writer: str, token: str, replay: Replay) -> tuple[StoredAlert, bool]:
        """The producer must also have a valid ingest credential."""
        self._require_writer(writer)
        event = replay.closure()
        self._require(token, replay, write=True)
        self._read_frame(replay, int(event.confirmation_ns))
        self._require_writer(writer)
        self._require(token, replay, write=True)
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

    def frame(self, token: str, replay: Replay, alert_id: str, pts: int) -> bytes:
        """One frame per request. Never retain a grant across reads."""
        allowed = False
        try:
            self._require(token, replay, write=False)
            data = self._evidence(replay, alert_id, pts)
            self._require(token, replay, write=False)
            allowed = True
            return data
        finally:
            self.audit(alert_id if re.fullmatch("[0-9a-f]{32}", alert_id) else "", allowed)

    def review(self, token: str, replay: Replay, request: ReviewRequest) -> StoredAlert:
        # A previous successful view is not a permanent capability. Recheck
        # availability and current authorization before the repository call.
        if self._require(token, replay, write=True) != request.audit_ref:
            raise PermissionError("Wrong reviewer")
        self._evidence(replay, request.alert_id, int(replay.closure().confirmation_ns))
        if self._require(token, replay, write=True) != request.audit_ref:
            raise PermissionError("Wrong reviewer")
        return self.repo.review(request, actions=True)
