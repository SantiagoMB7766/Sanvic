"""Prevalidate and deliver complete synthetic-adapter-fixture/v1 documents."""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException, IncompleteRead
import json
import os
from pathlib import Path
import re
import socket
import sys
from threading import Timer
import time
from typing import Literal, TypedDict

from .alerts import (
    MAX_EVENT_BYTES, AlertError, SyntheticEvent, _REVIEW_REASONS, _is_id,
    _is_synthetic_id, _is_uint63, decode_event, decode_message,
)
from .synthetic_alerts import _encode_synthetic_event

MAX_FIXTURE_BYTES = 64 * 1024
MAX_RECORDS = 256
_ATTEMPT_SECONDS = 5.0
_EVENT_SECONDS = 30.0
_RETRY_DELAYS = (0.25, 0.5)
_FIXTURE_FIELDS = {
    "schema_version", "kind", "time_basis", "source_id", "session_id", "scenario_id",
    "end_ns", "records",
}
_RECORD_FIELDS = {"sequence", "start_ns", "end_ns", "status"}
_REASONS = {
    "observation": ("no_detections", "signal_only"),
    "skipped": ("cadence_skip",),
    "gap": ("capture_gap",),
    "error": ("capture_failed", "inference_failed"),
    "abstain": ("insufficient_evidence", "occlusion"),
}
_ALERT_FIELDS = {
    "schema_version", "kind", "alert_id", "event_id", "source_id", "session_id",
    "event_type", "start_ns", "end_ns", "admitted_at_ns", "uncertainty",
    "scenario_id", "scenario_sequence", "state", "revision", "review",
}
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,18})")


class FixtureError(ValueError):
    def __init__(self, code: Literal["invalid_fixture", "unsupported_version"]) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PreparedEvent:
    sequence: int
    body: bytes
    event: SyntheticEvent


@dataclass(frozen=True, slots=True)
class Omission:
    sequence: int
    status: str
    reason: str


class Sent(TypedDict):
    sequence: int
    result: Literal["sent"]
    http_status: Literal[200, 201]
    alert_id: str


class NotSent(TypedDict):
    sequence: int
    result: Literal["not_sent"]
    status: str
    reason: str


class DeliveryFailed(TypedDict):
    sequence: int
    result: Literal["delivery_failed"]
    code: Literal["id_conflict", "capacity", "http_rejected", "outcome_unknown"]


class NotAttempted(TypedDict):
    sequence: int
    result: Literal["not_attempted"]


DeliveryResult = Sent | NotSent | DeliveryFailed | NotAttempted


def prepare_fixture(payload: bytes) -> tuple[PreparedEvent | Omission, ...]:
    """Validate all records and all translated HTTP bodies before any delivery."""
    invalid = FixtureError("invalid_fixture")
    if len(payload) > MAX_FIXTURE_BYTES:
        raise invalid
    try:
        data = decode_message(payload)
    except AlertError:
        raise invalid from None
    if not isinstance(data, dict):
        raise invalid
    kind, version = data.get("kind"), data.get("schema_version")
    if type(kind) is not str or type(version) is not int:
        raise invalid
    if kind != "synthetic_adapter_fixture" or version != 1:
        raise FixtureError("unsupported_version")
    if data.keys() != _FIXTURE_FIELDS or data["time_basis"] != "synthetic":
        raise invalid

    source_id, session_id, scenario_id = data["source_id"], data["session_id"], data["scenario_id"]
    fixture_end, records = data["end_ns"], data["records"]
    if (
        not _is_synthetic_id(source_id) or not _is_synthetic_id(session_id)
        or not _is_id(scenario_id) or not _is_uint63(fixture_end) or fixture_end == 0
        or not isinstance(records, list) or not 1 <= len(records) <= MAX_RECORDS
    ):
        raise invalid

    prepared: list[PreparedEvent | Omission] = []
    previous_end = 0
    for sequence, record in enumerate(records):
        if not isinstance(record, dict) or not _RECORD_FIELDS <= record.keys():
            raise invalid
        index, start_ns, end_ns = record["sequence"], record["start_ns"], record["end_ns"]
        status = record["status"]
        if (
            not _is_uint63(index) or index != sequence
            or not _is_uint63(start_ns) or not _is_uint63(end_ns)
            or start_ns != previous_end or not start_ns < end_ns <= fixture_end
            or type(status) is not str
        ):
            raise invalid
        previous_end = end_ns
        if status == "event":
            uncertainty = record.get("uncertainty", "none_known")
            if (
                record.keys() - {"uncertainty"} != _RECORD_FIELDS
                or uncertainty not in ("none_known", "synthetic_uncertainty")
            ):
                raise invalid
            body = _encode_synthetic_event(
                source_id, session_id, scenario_id, sequence, start_ns, end_ns, uncertainty,
            )
            try:
                event = decode_event(body)
            except AlertError:
                raise invalid from None
            prepared.append(PreparedEvent(sequence, body, event))
        else:
            reason = record.get("reason")
            if record.keys() != _RECORD_FIELDS | {"reason"} or reason not in _REASONS.get(status, ()):
                raise invalid
            prepared.append(Omission(sequence, status, reason))
    if previous_end != fixture_end:
        raise invalid
    return tuple(prepared)


def _decimal_ns(value: object) -> bool:
    return isinstance(value, str) and _DECIMAL.fullmatch(value) is not None and _is_uint63(int(value))


def _matching_alert(payload: bytes, entry: PreparedEvent, *, allow_reviewed: bool) -> str | None:
    try:
        data = decode_message(payload)
    except AlertError:
        return None
    event = entry.event
    assert event.metadata is not None
    if (
        not isinstance(data, dict) or data.keys() != _ALERT_FIELDS
        or type(data["schema_version"]) is not int or data["schema_version"] != 1
        # A generic technical ID need not be addressable by the backend's
        # detail and review routes. A malformed success may still have committed.
        or data["kind"] != "alert" or type(data["alert_id"]) is not str
        or not re.fullmatch(r"[a-f0-9]{32}", data["alert_id"])
        or data["event_id"] != event.event_id or data["source_id"] != event.source_id
        or data["session_id"] != event.session_id or data["event_type"] != event.event_type
        or data["start_ns"] != str(event.start_ns) or data["end_ns"] != str(event.end_ns)
        or data["uncertainty"] != event.uncertainty or data["scenario_id"] != event.metadata.scenario_id
        or data["scenario_sequence"] != str(entry.sequence) or not _decimal_ns(data["admitted_at_ns"])
        or type(data["revision"]) is not int
    ):
        return None
    state, review = data["state"], data["review"]
    if state == "pending_review" and data["revision"] == 0 and review is None:
        return data["alert_id"]
    if (
        allow_reviewed and isinstance(state, str) and state in _REVIEW_REASONS
        and data["revision"] == 1 and isinstance(review, dict)
        and review.keys() == {"reason_code", "reviewed_at_ns"}
        and isinstance(review["reason_code"], str) and review["reason_code"] in _REVIEW_REASONS[state]
        and _decimal_ns(review["reviewed_at_ns"])
    ):
        return data["alert_id"]
    return None


def _confirmation(payload: bytes, entry: PreparedEvent, status: int) -> str | None:
    return _matching_alert(payload, entry, allow_reviewed=status == 200)


def pending_review_id(fixture: bytes, result: DeliveryResult, detail: bytes) -> str | None:
    """Match one sent result against an independently retrieved pending alert.

    The authorized reader supplies the body of a successful detail GET.
    No credentials, storage or HTTP here. A match is a snapshot, not a
    permission or a substitute for the server's review revision check.
    Invalid fixtures raise FixtureError as in deliver_fixture.
    """
    prepared = prepare_fixture(fixture)
    if (type(result) is not dict or result.keys() != {"sequence", "result", "http_status", "alert_id"}
            or result["result"] != "sent" or type(result["alert_id"]) is not str
            or type(result["http_status"]) is not int or result["http_status"] not in (200, 201)
            or type(result["sequence"]) is not int or not 0 <= result["sequence"] < len(prepared)):
        return None
    entry = prepared[result["sequence"]]
    if isinstance(entry, Omission):
        return None
    actual = _matching_alert(detail, entry, allow_reviewed=False)
    return actual if actual == result["alert_id"] else None


class _TransportError(Exception):
    def __init__(self, may_have_written: bool) -> None:
        self.may_have_written = may_have_written


def _interrupt(sock: socket.socket) -> None:
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _post(port: int, token: str, body: bytes, timeout: float) -> tuple[int, bytes]:
    # Socket timeouts alone reset on I/O progress. Interrupt the connection
    # at the absolute deadline even if a response arrives one byte at a time.
    deadline = time.monotonic() + timeout
    conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
    timer = None
    may_have_written = False
    try:
        conn.connect()
        sock = conn.sock
        assert sock is not None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        timer = Timer(remaining, _interrupt, args=(sock,))
        timer.start()
        may_have_written = True
        conn.request("POST", "/api/v1/events", body=body, headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json",
            "Connection": "close",
        })
        with conn.getresponse() as response:
            payload = b""
            if response.status in (200, 201) and response.headers.get_content_type() == "application/json":
                length = response.length
                if length is None or length <= MAX_EVENT_BYTES:
                    payload = response.read(MAX_EVENT_BYTES + 1)
                    if length is not None and len(payload) != length:
                        raise IncompleteRead(payload)
            if time.monotonic() >= deadline:
                raise TimeoutError
            return response.status, payload
    except (OSError, HTTPException):
        raise _TransportError(may_have_written) from None
    finally:
        if timer is not None:
            timer.cancel()
        conn.close()


def _deliver(entry: PreparedEvent, port: int, token: str) -> Sent | DeliveryFailed:
    deadline = time.monotonic() + _EVENT_SECONDS
    uncertain = False
    code: Literal["id_conflict", "capacity", "http_rejected", "outcome_unknown"] = "http_rejected"
    for delay in (0.0, *_RETRY_DELAYS):
        if time.monotonic() + delay >= deadline:
            break
        if delay:
            time.sleep(delay)
        timeout = min(_ATTEMPT_SECONDS, deadline - time.monotonic())
        if timeout <= 0:
            break
        try:
            status, payload = _post(port, token, entry.body, timeout)
        except _TransportError as exc:
            uncertain |= exc.may_have_written
            continue
        if status == 200 or status == 201:
            alert_id = _confirmation(payload, entry, status)
            if alert_id is not None:
                return {
                    "sequence": entry.sequence, "result": "sent",
                    "http_status": 201 if status == 201 else 200, "alert_id": alert_id,
                }
            uncertain = True
            break
        if status in (408, 503):
            # The local API times out a request body before submission (408),
            # but a storage error (503) can also occur on close after commit.
            # Only a matching success can resolve a previous uncertain write.
            if status == 503:
                uncertain = True
            continue
        if status == 409:
            code = "id_conflict"
        elif status == 507:
            code = "capacity"
        break
    return {
        "sequence": entry.sequence, "result": "delivery_failed",
        "code": "outcome_unknown" if uncertain else code,
    }


def deliver_fixture(payload: bytes, *, port: int, ingest_token: str) -> list[DeliveryResult]:
    """Post events to the existing loopback API after complete prevalidation."""
    prepared = prepare_fixture(payload)
    if type(port) is not int or not 1 <= port <= 65535 or not re.fullmatch(r"[a-f0-9]{64}", ingest_token):
        raise ValueError("invalid_configuration")

    results: list[DeliveryResult] = []
    seen: dict[str, int] = {}
    stopped = False
    for entry in prepared:
        if isinstance(entry, Omission):
            results.append({
                "sequence": entry.sequence, "result": "not_sent", "status": entry.status, "reason": entry.reason,
            })
        elif stopped:
            results.append({"sequence": entry.sequence, "result": "not_attempted"})
        else:
            result = _deliver(entry, port, ingest_token)
            if result["result"] == "sent":
                # Each event in this fixture has a distinct identity. With
                # conflicting acknowledgements neither binding can be trusted.
                prior = seen.setdefault(result["alert_id"], entry.sequence)
                if prior != entry.sequence:
                    results[prior] = {
                        "sequence": prior, "result": "delivery_failed", "code": "outcome_unknown",
                    }
                    result = {
                        "sequence": entry.sequence, "result": "delivery_failed", "code": "outcome_unknown",
                    }
            results.append(result)
            stopped = result["result"] == "delivery_failed"
    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", help="UTF-8 fixture path or '-' for stdin")
    parser.add_argument("--port", type=int, required=True, help="Local backend port on 127.0.0.1")
    args = parser.parse_args(argv)
    try:
        if args.fixture == "-":
            payload = sys.stdin.buffer.read(MAX_FIXTURE_BYTES + 1)
        else:
            with Path(args.fixture).open("rb") as stream:
                payload = stream.read(MAX_FIXTURE_BYTES + 1)
    except OSError:
        print(json.dumps({"code": "invalid_fixture"}))
        return 2
    try:
        results = deliver_fixture(
            payload, port=args.port, ingest_token=os.environ.get("SANVIC_INGEST_TOKEN", ""),
        )
    except FixtureError as exc:
        print(json.dumps({"code": exc.code}))
        return 2
    except ValueError:
        print(json.dumps({"code": "invalid_configuration"}))
        return 2
    print(json.dumps({"results": results}))
    return int(any(result["result"] == "delivery_failed" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
