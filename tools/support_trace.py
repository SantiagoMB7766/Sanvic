"""Read-only checks on already admitted in-memory observations. No model or media I/O."""

from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
import sqlite3

from sanvic.action_demo import DemoFixture, Sample, deliver
from sanvic.action_events import ActionEvent, decode_action_event
from sanvic.action_producer import Interruption
from sanvic.backend.schemas import ActionAlertResponse
from sanvic.backend.storage import StoredAlert
from tools.mvp16 import canonical, check, fingerprint, history
from tools.mvp16_media import valid_receipt
from tools.mvp16_worker import STEP, validate_track
from tools.studio_local import witnessed
from tools.support_provenance import Run, digest


def audit_delivery(
    profile: DemoFixture, observations: tuple[Sample | Interruption, ...],
    evidence: list[dict], stored: list[StoredAlert], responses: list[dict],
    *, expected_input: str,
) -> dict:
    """Reconcile a complete, single-clip #285 trace with a same-revision readback.

    The custodian pins the profile AND observations before comparison. None scores
    are only for observed background; absence must enter as an interruption.
    """
    if not observations or not any(isinstance(x, Sample) for x in observations):
        raise ValueError("Missing observations")
    if any(type(x) not in (Sample, str) for x in observations):
        raise ValueError("Unknown observation, not verified background")
    raw = [asdict(x) if isinstance(x, Sample) else x for x in observations]
    if fingerprint([asdict(profile), raw]) != expected_input:
        raise ValueError("Source, recipe or observations changed")
    events: dict[str, ActionEvent] = {}

    def collect(event: ActionEvent) -> int:
        if event.event_id in events or decode_action_event(canonical(event.model_dump()).encode()) != event:
            raise ValueError("Duplicate or incompatible event")
        events[event.event_id] = event
        return 201

    replay = deliver(observations, collect, demo=profile)
    if len(replay) != len(evidence):
        raise ValueError("Missing or extra producer evidence")
    abstentions: Counter[str] = Counter()
    for expected, actual in zip(replay, evidence, strict=True):
        if "abstention" in expected:
            abstentions[expected["abstention"]] += 1
        else:
            if type(actual.get("http")) is not int or actual["http"] not in (200, 201):
                raise ValueError("Unconfirmed delivery")
            expected["http"] = actual["http"]
        if canonical(expected) != canonical(actual):
            raise ValueError("Producer evidence, indices or abstention changed")

    by_id = {r.alert_id: r for r in stored}
    if len(by_id) != len(stored) or len(stored) != len(events) or len(responses) != len(events):
        raise ValueError("Incomplete or duplicated readback")
    reviewed = 0
    for dto in responses:
        record = by_id.pop(dto.get("alert_id"), None)
        event = events.pop(dto.get("event_id"), None)
        if not record or not event or record.alert.event != event:
            # The r1 event ID alone does not bind context, confirmation or duration.
            raise ValueError("Stored action or identity changed")
        expected_dto = ActionAlertResponse.from_record(record).model_dump(mode="json")
        if canonical(expected_dto) != canonical(dto):
            raise ValueError("API projection or review changed")
        reviewed += record.alert.review is not None
    return {"observations": sum(isinstance(x, Sample) for x in observations),
            "events": len(stored), "reviewed": reviewed, "abstentions": dict(abstentions)}


def audit_linked_delivery(
    profile: DemoFixture, observations: tuple[Sample | Interruption, ...],
    evidence: list[dict], stored: list[StoredAlert], responses: list[dict],
    *, run: Run, session: str, job: str, attempt: str, native_rows: list[dict],
    expected_input: str, expected_link: str, permitted: Callable[[str, str, str], bool],
) -> dict:
    """Verify a custodian-pinned, single-attempt #285 readback without new storage.

    The producer must retain the pre-projection rows separately. Their seal
    binds the snapshot, not the truth of its origin or the model's efficacy.
    """
    def authorize() -> None:
        if (not all(type(k) is str and k.strip() for k in (session, job, attempt))
                or permitted(run.seal, job, attempt) is not True):
            raise PermissionError("Missing current run, job or attempt grant")

    authorize()
    if (profile.model_hash, profile.profile_hash) != (run.candidate, run.profile):
        raise ValueError("Candidate or profile differs from the sealed run")
    if not native_rows or any(type(row) is not dict or not row for row in native_rows):
        raise ValueError("Missing native rows")
    if expected_link != fingerprint([
        run.seal, session, job, attempt, fingerprint(native_rows), expected_input, evidence, responses,
    ]):
        raise ValueError("Unbound native trace, delivery or revision")
    result = audit_delivery(profile, observations, evidence, stored, responses, expected_input=expected_input)
    authorize()
    return result


def audit_segment(part: dict, rows: list[dict], *, original: str, offset: int) -> dict:
    """Compare #321 worker observations before projection with a verified journal part.

    Exclusively the generated CPU clock. `rows` are the merged rows at the
    worker's witnessed() boundary, not reconstructed from the lossy timeline.
    """
    mapping = part["map"]
    n = len(rows)
    if (type(offset) is not int or offset < 0 or offset % 256 or not 1 <= n <= 256
            or type(mapping["first"]) is not int or mapping["first"] != offset
            or not digest(original) or not digest(mapping.get("sha256"))
            or mapping.get("duration") != str((offset+n)*STEP)
            or mapping["original"] != original or not valid_receipt(part["transport"], mapping)
            or mapping["pts"] != [str((offset+i)*STEP) for i in range(n)]):
        raise ValueError("Source, segment clock or decoder receipt mismatch")
    witnessed(rows, n)
    if (part["observationDigest"] != fingerprint(rows)
            or canonical(rows[-1]["eof"]) != canonical(part["eof"])
            or part["nextState"] != "reset-window-producer-tracker"):
        raise ValueError("Unbound observations or terminal state")
    events = iter(part["events"])
    closures = lost = scored = 0
    abstentions: Counter[str] = Counter()
    for i, (row, projected, clock) in enumerate(zip(rows, part["timeline"], part["clocks"], strict=True)):
        ticks, num, den = clock
        if (any(type(x) is not int for x in clock) or num <= 0 or den <= 0
                or round(Fraction(ticks*num*10**9, den)) != i*STEP):
            raise ValueError("Native clock disagrees with PTS")
        kept = {k: row[k] for k in ("block", "decision", "scores", "track", "boundary") if k in row}
        if canonical(kept) != canonical(projected):
            raise ValueError("Timeline lost or altered evidence")
        box = row["track"]["box"]
        if box is not None:
            validate_track(box)
        if (box is None) != (row["decision"] == "absent"):
            raise ValueError("Tracking status mismatch")
        lost += box is None
        scored += "scores" in row
        for result in (row.get("result"), row.get("eof")):
            if not result:
                continue
            if result["end_ns"] is None:
                abstentions[result["reason"]] += 1
                continue
            action = result["run"]["action"]
            j = action["confirmation"]["frame_index"]
            if not 0 <= j <= i or rows[j]["track"]["box"] is None:
                raise ValueError("Unsupported confirmation")
            event = next(events, None)
            if not event or not event.get("image"):
                raise ValueError("Missing closure evidence")
            expected = dict(action=("lift", "place")[action["label"]],
                            first=offset+action["first"]["frame_index"], frame=offset+j,
                            end=offset+i, confirmationNs=mapping["pts"][j],
                            track=rows[j]["track"]["box"],
                            trail=[r["track"]["box"] for r in rows[max(0, j-12):j+1]],
                            image=event["image"], imageDigest=sha256(event["image"].encode()).hexdigest())
            if canonical(event) != canonical(expected):
                raise ValueError("Closure, geometry or confirmation changed")
            closures += 1
    if (len(part["events"]) != closures
            or canonical([lost, scored]) != canonical([part["lost"], part["scored"]])):
        raise ValueError("Extra closure or inconsistent coverage")
    return dict(frames=n, lost=lost, scored=scored, closures=closures, abstentions=dict(abstentions))


def audit_job(
    db: sqlite3.Connection, view: dict, *, owner: str, job: str, attempt: str,
    recipe: str, original: str, permitted: Callable[[], bool],
    traces: dict[int, list[dict]], receipts: dict[int, dict],
) -> dict:
    """Reconcile a quiescent #321 job against independent worker and decoder snapshots.

    Same-loop caller holds the slot and verifies the owner/session grant. No
    journal is opened, created, purged or repaired by this check.
    """
    def authorize() -> int:
        if not attempt or permitted() is not True:
            raise PermissionError("Missing current attempt or grant")
        source, actual, count = check(db, job, owner, attempt)
        if (source, actual) != (original, recipe) or not digest(recipe):
            raise ValueError("Source or worker recipe changed")
        return count

    count = authorize()
    parts, reviews = history(db, job, owner)
    verdicts = {(p, i): v for p, i, v in reviews}
    ready = {i*256: p for i, p in enumerate(parts) if p is not None}
    # history probes only scheduled offsets. One extra row suffices to reject.
    positions = db.execute("SELECT pos FROM parts WHERE job=? ORDER BY pos", (job,))
    if [row[0] for row in positions.fetchmany(len(ready)+1)] != list(ready):
        raise ValueError("Stored part positions disagree with the scheduled prefix")
    if not ready or ready.keys() != traces.keys() or ready.keys() != receipts.keys():
        raise ValueError("Missing or unexpected segment evidence")
    events = []
    lost = processed = 0
    abstentions: Counter[str] = Counter()
    for pos, part in ready.items():
        if (len(traces[pos]) != min(256, count-pos)
                or canonical(part["transport"]) != canonical(receipts[pos])):
            raise ValueError("Decoder or segment mismatch")
        summary = audit_segment(part, traces[pos], original=original, offset=pos)
        processed += summary["frames"]
        lost += summary["lost"]
        abstentions.update(summary["abstentions"])
        for i, e in enumerate(part["events"]):
            verdict = verdicts.pop((pos, i), None)
            if verdict not in (None, "confirm", "reject", "uncertain"):
                raise ValueError("Invalid review")
            events.append({k: e[k] for k in ("action", "frame", "end", "first")} | {"verdict": verdict})
    expected = dict(id=job, attempt=attempt, source="generated", camera="off", permission="valid",
                    total=count, processed=processed, lost=lost, events=events)
    states = ("complete",) if processed == count else ("paused", "interrupted")
    if (verdicts or view.get("state") not in states
            or canonical({k: view.get(k) for k in expected}) != canonical(expected)):
        raise ValueError("Job, attempt, closures or reviews disagree")
    authorize()
    return dict(processed=processed, complete=processed == count, lost=lost, closures=len(events),
                reviewed=len(reviews), abstentions=dict(abstentions))
