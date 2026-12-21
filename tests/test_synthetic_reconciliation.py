"""Reconcile synthetic receipts using separate API roles and a disposable journal."""
import json

import pytest

pytest.importorskip("fastapi")
import test_backend as backend
from sanvic import synthetic_adapter as adapter

local = backend.local
shared_fixture = backend.shared_fixture


def test_borrowed_id_rejected_before_review_and_after_restart(local, shared_fixture, monkeypatch):
    settings, headers = local
    first = json.dumps(shared_fixture).encode()
    second = json.dumps(shared_fixture | {"session_id": "synthetic-second"}).encode()
    route = "/api/v1/alerts/"
    actual = []

    def post(port, token, body, timeout):
        response = backend._send(client, headers, body)
        ack = response.json()
        actual.append(ack["alert_id"])
        if len(actual) == 2:
            ack["alert_id"] = actual[0]  # Other fields echo the second event exactly.
        return response.status_code, json.dumps(ack).encode()

    def submit(payload):
        return adapter.deliver_fixture(payload, port=18080, ingest_token="0"*64)[0]

    monkeypatch.setattr(adapter, "_post", post)
    with backend._client(settings) as client:
        original, crossed = submit(first), submit(second)
        assert original["alert_id"] == crossed["alert_id"] == actual[0] != actual[1]
        assert client.get(route + actual[0], headers=headers["ingest"]).status_code == 403

    with backend._client(settings) as client:
        def detail(index):
            response = client.get(route + actual[index], headers=headers["reader"])
            assert response.status_code == 200
            return response.content

        assert adapter.pending_review_id(first, original, detail(0)) == actual[0]
        assert adapter.pending_review_id(second, crossed, detail(0)) is None
        assert adapter.pending_review_id(second, crossed, detail(1)) is None
        retry = submit(second)
        assert retry["http_status"] == 200 and actual[2] == actual[1]
        verified = adapter.pending_review_id(second, retry, detail(1))
        assert verified == actual[1]
        response = client.post(route + verified + "/review", headers=headers["reviewer"], json=backend._REVIEW)
        assert response.status_code == 200
        assert adapter.pending_review_id(second, retry, detail(1)) is None
        assert json.loads(detail(0))["state"] == "pending_review"
        assert client.delete(route + verified, headers=headers["eraser"]).status_code == 200
        assert client.get(route + verified, headers=headers["reader"]).status_code == 404
        replacement = submit(second)
        assert replacement["http_status"] == 201 and actual[3] not in actual[:3]
        assert adapter.pending_review_id(second, retry, detail(3)) is None
