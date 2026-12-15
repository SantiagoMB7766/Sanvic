from dataclasses import asdict, replace

import pytest

from sanvic.action_demo import SYNTHETIC, deliver, fixture
from sanvic.backend.storage import Repository
from test_backend import _API, _REVIEW, _client
from tools.mvp16 import fingerprint
from tools.mvp16_media import PROTOCOL
from tools.support_trace import audit_delivery, audit_segment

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


def test_projected_timeline_cannot_hide_clock_geometry_or_phantom_event():
    rows = [dict(index=0, pts="0", decision="warmup", track={"box": [140, 0, 500, 640]},
                 block=0, boundary="start", eof=None)]
    mapping = dict(original="a"*64, first=256, pts=["10240000000"])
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
