"""Versioned synthetic events and bounded, local manual review."""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from threading import Lock
from typing import ClassVar, Literal, TypeGuard


MAX_EVENT_BYTES = 64 * 1024
MAX_NS = 2**63 - 1
_TECHNICAL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_SYNTHETIC_PREFIX = "synthetic-"
_EVENT_FIELDS = {
    "schema_version", "kind", "event_id", "source_id", "session_id", "taxonomy",
    "event_type", "start_ns", "end_ns", "evidence_frame_indexes", "confidence",
    "uncertainty",
}

Uncertainty = Literal["none_known", "synthetic_uncertainty"]
Decision = Literal["confirmed_observation", "dismissed"]
AlertState = Literal["pending_review", "confirmed_observation", "dismissed"]
ErrorCode = Literal[
    "invalid_message", "invalid_review", "id_conflict", "revision_conflict",
    "alert_not_found", "queue_full", "processing_error",
]
_REVIEW_REASONS = {
    "confirmed_observation": frozenset({"visible_example"}),
    "dismissed": frozenset({"insufficient_evidence", "test_discard"}),
}


class AlertError(ValueError):
    """Local error with a stable code and no input data in its message."""

    def __init__(self, code: ErrorCode, *, retryable: bool = False) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class SyntheticMetadata:
    scenario_id: str
    sequence: int


@dataclass(frozen=True, slots=True)
class SyntheticEvent:
    """Decoded v1 event; fixed wire fields are validated by decode_event."""

    schema_version: ClassVar[int] = 1
    kind: ClassVar[str] = "observable_event"
    taxonomy: ClassVar[str] = "toy-events-v1"
    event_type: ClassVar[str] = "generic_test"

    event_id: str
    source_id: str
    session_id: str
    start_ns: int
    end_ns: int
    uncertainty: Uncertainty
    metadata: SyntheticMetadata | None


def _is_id(value: object) -> TypeGuard[str]:
    return type(value) is str and _TECHNICAL_ID.fullmatch(value) is not None


def _is_synthetic_id(value: object) -> TypeGuard[str]:
    return (
        _is_id(value)
        and value.startswith(_SYNTHETIC_PREFIX)
        and len(value) > len(_SYNTHETIC_PREFIX)
    )


def _is_uint63(value: object) -> TypeGuard[int]:
    return type(value) is int and 0 <= value <= MAX_NS


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise AlertError("invalid_message")
        result[key] = value
    return result


def _reject_noninteger(_: str) -> None:
    raise AlertError("invalid_message")


def _parse_integer(text: str) -> int:
    # No field in this profile can contain an integer above the int64 range.
    if len(text) > 20:
        raise AlertError("invalid_message")
    return int(text)


def _decode_metadata(extensions: object) -> SyntheticMetadata:
    if not isinstance(extensions, dict) or extensions.keys() != {"sanvic.synthetic"}:
        raise AlertError("invalid_message")
    metadata = extensions["sanvic.synthetic"]
    if not isinstance(metadata, dict) or metadata.keys() != {"scenario_id", "sequence"}:
        raise AlertError("invalid_message")
    scenario, sequence = metadata["scenario_id"], metadata["sequence"]
    if not _is_id(scenario) or not _is_uint63(sequence):
        raise AlertError("invalid_message")
    return SyntheticMetadata(scenario, sequence)


def decode_message(payload: bytes) -> object:
    """Decode bounded profile JSON with unique keys and integer-only numbers."""
    if type(payload) is not bytes or len(payload) > MAX_EVENT_BYTES:
        raise AlertError("invalid_message")
    try:
        return json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_noninteger,
            parse_float=_reject_noninteger,
            parse_int=_parse_integer,
        )
    except AlertError:
        raise
    except (ValueError, RecursionError):
        raise AlertError("invalid_message") from None


def decode_event(payload: bytes) -> SyntheticEvent:
    """Decode one UTF-8 message (up to 64 KiB), rejecting anything outside v1."""
    data = decode_message(payload)

    if not isinstance(data, dict) or data.keys() - {"extensions"} != _EVENT_FIELDS:
        raise AlertError("invalid_message")
    if (
        type(data["schema_version"]) is not int
        or data["schema_version"] != SyntheticEvent.schema_version
        or data["kind"] != SyntheticEvent.kind
        or data["taxonomy"] != SyntheticEvent.taxonomy
        or data["event_type"] != SyntheticEvent.event_type
        or data["evidence_frame_indexes"] != []
        or data["confidence"] != {"kind": "unknown", "value": None}
    ):
        raise AlertError("invalid_message")

    event_id, source_id, session_id = data["event_id"], data["source_id"], data["session_id"]
    start_ns, end_ns = data["start_ns"], data["end_ns"]
    uncertainty = data["uncertainty"]
    if (
        not _is_id(event_id)
        or not _is_synthetic_id(source_id)
        or not _is_synthetic_id(session_id)
        or not _is_uint63(start_ns)
        or not _is_uint63(end_ns)
        or end_ns <= start_ns
        or uncertainty not in (["none_known"], ["synthetic_uncertainty"])
    ):
        raise AlertError("invalid_message")

    metadata = _decode_metadata(data["extensions"]) if "extensions" in data else None
    return SyntheticEvent(event_id, source_id, session_id, start_ns, end_ns, uncertainty[0], metadata)


@dataclass(frozen=True, slots=True)
class Review:
    alert_id: str
    previous_state: Literal["pending_review"]
    state: Decision
    revision: int
    audit_ref: str
    reason_code: str
    reviewed_at_ns: int
    sequence: int


@dataclass(frozen=True, slots=True)
class Alert:
    event: SyntheticEvent
    state: AlertState = "pending_review"
    revision: int = 0
    review: Review | None = None

    @property
    def event_id(self) -> str:
        return self.event.event_id

    @property
    def alert_id(self) -> str:
        # A separate namespace by kind gives a reversible, collision-free 1:1 ID.
        return self.event_id


@dataclass(frozen=True, slots=True)
class ReviewRequest:
    alert_id: str
    expected_revision: int
    decision: Decision
    audit_ref: str
    reason_code: str

    def __post_init__(self) -> None:
        if (
            not _is_id(self.alert_id)
            or not _is_uint63(self.expected_revision)
            or type(self.decision) is not str
            or self.decision not in _REVIEW_REASONS
            or not _is_id(self.audit_ref)
            or type(self.reason_code) is not str
            or self.reason_code not in _REVIEW_REASONS[self.decision]
        ):
            raise AlertError("invalid_review")

    def needs_transition(self, alert: Alert | None) -> bool:
        """Check the stored alert; False means exact replay of a committed decision."""
        if alert is None:
            raise AlertError("alert_not_found")
        previous = alert.review
        if previous is not None:
            if (
                self.expected_revision == previous.revision - 1
                and (self.decision, self.audit_ref, self.reason_code)
                == (previous.state, previous.audit_ref, previous.reason_code)
            ):
                return False
            raise AlertError("revision_conflict")
        if self.expected_revision != alert.revision:
            raise AlertError("revision_conflict")
        return True


def read_clock_ns(clock_ns: Callable[[], int]) -> int:
    try:
        now = clock_ns()
    except Exception:
        raise AlertError("processing_error", retryable=True) from None
    if not _is_uint63(now):
        raise AlertError("processing_error", retryable=True)
    return now


class ReviewQueue:
    """Thread-safe FIFO admission with immutable snapshots and one review per alert.

    Capacity counts all accepted events, including finalized alerts. There is no
    eviction, so deduplication and the audit record survive for this queue's lifetime.
    """

    def __init__(self, capacity: int = 256, *, clock_ns: Callable[[], int] = time.time_ns) -> None:
        if type(capacity) is not int or capacity <= 0 or not callable(clock_ns):
            raise ValueError("Invalid review queue configuration")
        self._capacity = capacity
        self._clock_ns = clock_ns
        self._lock = Lock()
        self._alerts: dict[str, Alert] = {}
        self._review_count = 0

    def submit(self, payload: bytes) -> Alert:
        """Validate before admission; equivalent replays return the current alert."""
        event = decode_event(payload)
        with self._lock:
            existing = self._alerts.get(event.event_id)
            if existing is not None:
                if existing.event != event:
                    raise AlertError("id_conflict")
                return existing
            if len(self._alerts) >= self._capacity:
                raise AlertError("queue_full")
            alert = Alert(event)
            self._alerts[alert.alert_id] = alert
            return alert

    def pending(self) -> tuple[Alert, ...]:
        """Return the pending alerts in admission order."""
        with self._lock:
            return tuple(alert for alert in self._alerts.values() if alert.state == "pending_review")

    def audit_log(self) -> tuple[Review, ...]:
        """Return decisions in commit order, independent of the wall clock."""
        with self._lock:
            reviews = [alert.review for alert in self._alerts.values() if alert.review is not None]
        return tuple(sorted(reviews, key=lambda review: review.sequence))

    def review(
        self,
        alert_id: str,
        expected_revision: int,
        decision: Decision,
        audit_ref: str,
        reason_code: str,
    ) -> Alert:
        """Apply one manual decision or replay the exact previously accepted command."""
        request = ReviewRequest(alert_id, expected_revision, decision, audit_ref, reason_code)
        with self._lock:
            alert = self._alerts.get(alert_id)
            needs_transition = request.needs_transition(alert)
            assert alert is not None
            if not needs_transition:
                return alert

            record = Review(
                alert_id, "pending_review", decision, alert.revision + 1,
                audit_ref, reason_code, read_clock_ns(self._clock_ns), self._review_count + 1,
            )
            updated = replace(alert, state=decision, revision=record.revision, review=record)
            self._alerts[alert_id] = updated
            self._review_count = record.sequence
            return updated
