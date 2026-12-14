from dataclasses import replace

import pytest

from test_backend import _API, _REVIEW, _client

pytest_plugins = ("test_backend",)


CLIP, CONTEXT = "a" * 32, "b" * 32
BASE = 2**53 + 1
EVENT = {
    "schema_version": 1, "kind": "observable_action", "action": "lift",
    "clip_id": CLIP, "context_id": CONTEXT, "block_index": "0",
    "start_ns": str(BASE), "confirmation_ns": str(BASE + 100),
    "last_admitted_ns": str(BASE + 100), "end_ns": str(BASE + 200),
    "duration_ns": str(BASE + 500), "close_reason": "observed_background",
    "model_sha256": "c" * 64, "profile_sha256": "d" * 64,
}
EVENTS = f"{_API}/action-events"
ALERTS = f"{_API}/action-alerts"


def test_action_api_is_opt_in(local):
    settings, headers = local
    with _client(settings) as app:
        assert app.post(EVENTS, json=EVENT, headers=headers["ingest"]).status_code == 404


def test_action_replay_review_audit_and_legacy_isolation(local):
    base_settings, headers = local
    settings = replace(base_settings, action_contexts=((CLIP, CONTEXT),))
    with _client(settings) as app:
        assert app.post(EVENTS, json=EVENT, headers=headers["reader"]).status_code == 403
        assert app.post(EVENTS, json=EVENT | {"context_id": "f" * 32},
                        headers=headers["ingest"]).status_code == 403
        admitted = app.post(EVENTS, json=EVENT, headers=headers["ingest"])
        assert admitted.status_code == 201
        alert = admitted.json()
        assert alert["event"] == EVENT
        path = f"{ALERTS}/{alert['alert_id']}"
        assert app.get(path, headers=headers["reader"]).json() == alert
        assert app.get(f"{_API}/alerts/{alert['alert_id']}", headers=headers["reader"]).status_code == 404
        assert app.get(f"{_API}/alerts", headers=headers["reader"]).json()["items"] == []
        assert app.post(EVENTS, json=EVENT | {"last_admitted_ns": str(BASE + 101)},
                        headers=headers["ingest"]).status_code == 409
        assert app.post(f"{path}/review", json=_REVIEW, headers=headers["reader"]).status_code == 403
        assert app.post(f"{path}/review", json=_REVIEW, headers=headers["reviewer"]).json()["revision"] == 1

    with _client(settings) as restarted:
        replay = restarted.post(EVENTS, json=EVENT, headers=headers["ingest"])
        assert replay.status_code == 200 and replay.json()["alert_id"] == alert["alert_id"]
        assert replay.json()["revision"] == 1
        assert restarted.get(ALERTS, headers=headers["reader"]).json()["items"] == [replay.json()]
        audit = restarted.get(f"{_API}/audit", headers=headers["admin"]).json()["items"]
        assert len(audit) == 1 and audit[0]["alert_id"] == alert["alert_id"]


@pytest.mark.parametrize("changes", [
    {"schema_version": True}, {"start_ns": BASE}, {"start_ns": "00"},
    {"end_ns": EVENT["last_admitted_ns"]}, {"duration_ns": str(2**63)},
    {"context_id": "../clip.mp4"}, {"close_reason": "truncated"}, {"path": "clip.mp4"},
])
def test_action_endpoint_rejects_bad_wire_messages(local, changes):
    settings, headers = local
    with _client(replace(settings, action_contexts=((CLIP, CONTEXT),))) as app:
        response = app.post(EVENTS, json=EVENT | changes, headers=headers["ingest"])
        assert response.status_code == 400
        assert app.get(ALERTS, headers=headers["reader"]).json()["items"] == []
