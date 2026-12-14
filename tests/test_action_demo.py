from dataclasses import replace

import pytest

from sanvic.action_demo import BASE, CLIP, CONTEXT, SCORES, STEP, deliver, fixture
from test_backend import _API, _REVIEW, _client

pytest_plugins = ("test_backend",)


@pytest.mark.parametrize("reason", ["cut", "reset", "uncovered", "stream_end", "background"])
def test_no_delivery_without_closure(reason):
    first, second, edge, *_ = fixture()
    stream = {
        "background": [replace(first, scores=None), replace(second, scores=None), edge],
        "stream_end": [first, second],
        "uncovered": [first, second, replace(edge, cell=None)],
    }.get(reason, [first, second, reason, edge])
    rows = deliver(stream, lambda _: pytest.fail("unexpected POST"))
    if reason == "background":
        assert not rows
    else:
        assert rows[0]["abstention"] == reason and rows[0]["end_ns"] is None


def test_change_and_reset_preserve_blocks():
    first, second, edge, third, fourth, *_ = fixture()
    stream = [first, second, replace(edge, scores=SCORES[1]), "reset",
              replace(edge, cell=None), third, fourth]
    # Repeated PTS is a conflict even after reset. No cross-block confirmation.
    events = []
    deliver(stream, events.append)
    assert [(e.action, e.close_reason) for e in events] == [("lift", "class_change")]
    events.clear()
    deliver([first, second, "reset", replace(edge, scores=SCORES[1], cell=None),
             third, replace(fourth, scores=None)], events.append)
    assert [(e.action, e.block_index) for e in events] == [("place", "1")]


def test_producer_delivery_restart(local):
    base, headers = local
    settings = replace(base, action_contexts=((CLIP, CONTEXT),))
    for expected in (201, 200):
        with _client(settings) as api:
            def post(event):
                return api.post(f"{_API}/action-events", headers=headers["ingest"],
                                json=event.model_dump()).status_code

            accepted, omitted = deliver(fixture(), post)
            assert accepted["http"] == expected
            assert omitted["abstention"] == "cut"
            path = f"{_API}/action-alerts"
            alert, = api.get(path, headers=headers["reader"]).json()["items"]
            assert alert["event"]["start_ns"] == str(BASE)
            assert alert["event"]["end_ns"] == str(BASE + STEP * 2)
            if expected == 201:
                reviewed = api.post(f"{path}/{alert['alert_id']}/review", json=_REVIEW,
                                    headers=headers["reviewer"]).json()
            else:
                assert alert == reviewed and alert["revision"] == 1
                assert len(api.get(f"{_API}/audit", headers=headers["admin"]).json()["items"]) == 1
