from dataclasses import asdict, replace
from hashlib import sha256
import os
from time import time

import pytest

from sanvic.action_demo import SYNTHETIC, deliver, fixture
from sanvic.backend.storage import Repository
from test_backend import _API, _REVIEW, _client
from test_support_provenance import plan
from tools import action_dino_lab as lab, mvp16
from tools.mvp16 import canonical, fingerprint
from tools.mvp16_media import PROTOCOL
from tools.mvp16_worker import STEP
from tools.support_trace import audit_delivery, audit_job, audit_linked_delivery, audit_segment

pytest_plugins = ("test_backend",)


def test_compare_stored_and_api_with_omissions_and_non_identity_fields(local):
    settings, headers = local
    settings = replace(settings, action_contexts=((SYNTHETIC.clip, SYNTHETIC.context),))
    with _client(settings) as api:
        rows = deliver(fixture(), lambda event: api.post(
            f"{_API}/action-events", headers=headers["ingest"], json=event.model_dump()).status_code)
        path = f"{_API}/action-alerts"
        item, = api.get(path, headers=headers["reader"]).json()["items"]
        reviewed = api.post(f"{path}/{item['alert_id']}/review", json=_REVIEW,
                            headers=headers["reviewer"]).json()
    repo = Repository(settings)
    record = repo.get(item["alert_id"], actions=True)
    pin = fingerprint([asdict(SYNTHETIC), [x if isinstance(x, str) else asdict(x) for x in fixture()]])

    def check(response, evidence=rows, stored=record):
        return audit_delivery(SYNTHETIC, fixture(), evidence, [stored], [response], expected_input=pin)

    assert check(reviewed) == dict(observations=6, events=1, reviewed=1, abstentions={"cut": 1})
    for changed in (item, dict(reviewed, revision=True), dict(reviewed, event=dict(
            reviewed["event"], confirmation_ns=int(reviewed["event"]["confirmation_ns"])))):
        with pytest.raises(ValueError, match="API"):
            check(changed)
    with pytest.raises(ValueError, match="evidence"):
        check(reviewed, rows[:1])
    event = record.alert.event.model_copy(update={"context_id": "b"*32})
    assert event.event_id == record.alert.event.event_id
    with pytest.raises(ValueError, match="Stored"):
        check(reviewed, stored=replace(record, alert=replace(record.alert, event=event)))

    run = replace(plan()[0], candidate=SYNTHETIC.model_hash, profile=SYNTHETIC.profile_hash)
    native = [{"decision": "warmup"}, *[asdict(x) if not isinstance(x, str) else {"cut": True}
                                        for x in fixture()]]
    link = fingerprint([run.seal, "s", "j", "a", fingerprint(native), pin, rows, [reviewed]])

    def linked(**changes):
        options = dict(run=run, session="s", job="j", attempt="a", native_rows=native,
                       expected_input=pin, expected_link=link, permitted=lambda *_: True)
        return audit_linked_delivery(SYNTHETIC, fixture(), rows, [record], [reviewed], **(options | changes))

    assert linked() == check(reviewed)
    before_review = fingerprint([run.seal, "s", "j", "a", fingerprint(native), pin, rows, [item]])
    for changed in (dict(attempt="b"), dict(session="t"), dict(job="k"), dict(native_rows=native[1:]),
                    dict(expected_link=before_review),
                    dict(run=replace(run, source="e"*64)), dict(run=replace(run, profile="b"*64))):
        with pytest.raises(ValueError):
            linked(**changed)
    grant = iter((True, False))
    with pytest.raises(PermissionError):
        linked(permitted=lambda *ids: ids == (run.seal, "j", "a") and next(grant))


def test_projected_timeline_cannot_hide_clock_geometry_or_phantom_event():
    rows = [dict(index=0, pts="0", decision="warmup", track={"box": [140, 0, 500, 640]},
                 block=0, boundary="start", eof=None)]
    mapping = dict(original="a"*64, sha256="d"*64, first=256, pts=["10240000000"],
                   duration=str(257*STEP))
    receipt = dict(protocol=PROTOCOL, frames=1, map_sha256=fingerprint(mapping), packet_sha256="b"*64)
    part = dict(map=mapping, transport=receipt, observationDigest=fingerprint(rows), eof=None,
                nextState="reset-window-producer-tracker", clocks=[[0, 1, 600]], events=[],
                timeline=[{k: rows[0][k] for k in ("track", "decision", "block", "boundary")}],
                lost=0, scored=0)

    def check(**updates):
        return audit_segment(dict(part, **updates), rows, original=mapping["original"], offset=256)

    assert check()["scored"] == 0
    for change in (dict(events=[False]), dict(clocks=[[1, 1, 600]]), dict(scored=False),
                   dict(timeline=[dict(part["timeline"][0], track={"box": None})])):
        with pytest.raises(ValueError):
            check(**change)


@pytest.mark.skipif(os.name != "posix", reason="POSIX journal")
@pytest.mark.parametrize("off_schedule", [1, 768])
def test_job_reconciles_real_journal_attempt_and_review(tmp_path, off_schedule):
    source, recipe = "a"*64, "b"*64
    gate = lab.ActionProducer(lab.PROFILE, 256*STEP)
    rows = []
    box = [140, 0, 500, 640]
    for i in range(256):
        row = dict(index=i, pts=str(i*STEP), block=0, boundary="start" if not i else None,
                   decision="warmup", track={"box": box})
        if i >= 4:
            scores = [.9, .05, .05] if i < 10 else [.05, .05, .9]
            result = gate.update(lab.ObservationRef("generated-v4", i*STEP, i),
                                 tuple(scores[:2]) if i < 10 else None,
                                 previous_cell=lab.Interval((i-1)*STEP, i*STEP))
            row.update(scores=scores, result=lab._record(result),
                           decision="lift" if i < 10 else "background")
        rows.append(row)
    rows[-1]["eof"] = lab._record(gate.finish())
    mapping = dict(original=source, first=0, sha256="d"*64, pts=[r["pts"] for r in rows],
                   duration=str(256*STEP))
    receipt = dict(protocol=PROTOCOL, frames=256, map_sha256=fingerprint(mapping), packet_sha256="b"*64)
    event = dict(action="lift", first=4, frame=9, end=10, track=box, trail=[box]*10,
                 image="x", imageDigest=sha256(b"x").hexdigest(), confirmationNs=str(9*STEP))
    part = dict(map=mapping, transport=receipt, observationDigest=fingerprint(rows), eof=None,
                nextState="reset-window-producer-tracker", clocks=[[i, 1, 25] for i in range(256)],
                timeline=[{k: r[k] for k in ("track", "decision", "block", "boundary", "scores")
                           if k in r} for r in rows], lost=0, scored=252, events=[event])
    tmp_path.chmod(0o700)
    with mvp16.journal(tmp_path) as db:
        key = mvp16.grant(db, "owner", source, recipe, 600, time()+60)
        db.execute("UPDATE jobs SET attempt='current'")
        db.execute("INSERT INTO parts VALUES(?,?,?,?)", (key, 0, canonical(part), fingerprint([key, 0, part])))
        view = dict(mvp16.snapshot(db, key, "owner"), id=key, attempt="current")
        args = dict(owner="owner", job=key, attempt="current", original=source, recipe=recipe,
                    traces={0: rows}, receipts={0: receipt}, permitted=lambda: True)
        assert not audit_job(db, view, **args)["complete"]
        mvp16.review(db, key, "owner", 0, 0, "uncertain")
        with pytest.raises(ValueError, match="reviews"):
            audit_job(db, view, **args)
        view["events"][0]["verdict"] = "uncertain"
        assert audit_job(db, view, **args)["reviewed"] == 1
        db.execute("INSERT INTO parts VALUES(?,?,?,?)", (
            key, off_schedule, canonical(part), fingerprint([key, off_schedule, part])))
        assert mvp16.history(db, key, "owner")[0] == [part, None, None]
        changes = db.total_changes
        with pytest.raises(ValueError, match="positions"):
            audit_job(db, view, **args)
        assert db.total_changes == changes
        db.execute("DELETE FROM parts WHERE job=? AND pos=?", (key, off_schedule))
        db.execute("UPDATE jobs SET attempt='other'")
        with pytest.raises(PermissionError):
            audit_job(db, view, **args)
