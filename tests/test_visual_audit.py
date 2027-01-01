from contextlib import closing
from dataclasses import replace
import hashlib
import hmac
import json
import sqlite3

import pytest

pytest.importorskip("fastapi")
from test_studio_visual_review import host, journal_run  # noqa: F401
from tools.visual_audit import ReviewAudit

PAGE = "/studio/visual-page-0"
POST = "/studio/visual-mark"


@pytest.fixture
def ready(journal_run, tmp_path):  # noqa: F811
    run, launch, headers, calls, now = journal_run
    binding = run()
    enabled = [True]
    audit = ReviewAudit(tmp_path / "marks.db", b"x"*32, lambda: enabled[0])
    audit.provision(binding.reviewer, binding.witness, allowed=lambda: True)
    return replace(binding, audit=audit), launch, headers, enabled, calls


def test_reopen_correct_and_verify_independently(ready):
    b, launch, headers, enabled, calls = ready
    original = b.database.read_bytes()
    with launch(b) as client:
        client.headers.update(headers["chosen"])
        frame = client.get(PAGE).json()["frames"][3]
        view = frame.pop("assisted")
        assert view["revision"] == 0 and view["choice"] is None
        command = dict(index=3, stamp=view["stamp"], choice="inspect")
        assert client.get(POST).status_code == 405
        assert client.post(POST, json=command, headers=headers["other"]).status_code == 403
        assert client.post(POST, json=command, headers=headers["reader"]).status_code == 403
        assert client.post(POST, json=dict(command, index=2)).status_code == 409
        for change in (dict(index=True), dict(choice="lift"), dict(reviewer="unknown")):
            assert client.post(POST, json=command | change).status_code == 400
        assert client.post(POST, json={"data": "a"*300}).status_code == 413
        first = client.post(POST, json=command).json()
        assert first["revision"] == 1
        assert client.post(POST, json=command).status_code == 409
    with launch(b) as client:
        client.headers.update(headers["chosen"])
        assert client.get(PAGE).json()["frames"][3]["assisted"] == first
        command["stamp"] = first["stamp"]
        assert client.post(POST, json=command).json() == first
        command["choice"] = "uncertain"
        assert client.post(POST, json=command).json()["revision"] == 2
        enabled[0] = False
        assert client.post(POST, json=command).status_code == 403
        assert client.get(PAGE).status_code == 403
    assert original == b.database.read_bytes() and calls == list(range(6))
    with pytest.raises(PermissionError):
        b.audit.history(b, allowed=lambda: True)
    enabled[0] = True
    rows = b.audit.history(b, allowed=lambda: True)
    assert [r["choice"] for r in rows] == ["inspect", "uncertain"]
    assert rows[0]["basis"] == hashlib.sha256(json.dumps(
        frame, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    from dataclasses import asdict
    def sign(values):
        return hmac.new(b"x"*32, json.dumps(values, sort_keys=True, separators=(",", ":")).encode(),
                        "sha256").hexdigest()
    prior = sign(["assisted-review/v1", b.reviewer, asdict(b.witness)])
    for i, row in enumerate(rows, 1):
        prior = sign([prior, i, 3, 72, row["basis"], row["choice"], row["recorded_ns"]])
        assert prior == row["receipt"]


@pytest.mark.parametrize("fault", ["edit", "delete", "key", "witness", "retired"])
def test_no_write_on_broken_binding(ready, fault):
    b, launch, headers, enabled, calls = ready
    with launch(b) as client:
        client.headers.update(headers["chosen"])
        view = client.get(PAGE).json()["frames"][0]["assisted"]
        mark = dict(index=0, stamp=view["stamp"], choice="consistent")
        assert client.post(POST, json=mark).status_code == 200
    if fault in ("edit", "delete"):
        with closing(sqlite3.connect(b.audit.path)) as db, db:
            db.execute("DELETE FROM history" if fault == "delete" else "UPDATE history SET choice='inspect'")
    elif fault == "key":
        b = replace(b, audit=replace(b.audit, key=b"y"*32))
    elif fault == "witness":
        b = replace(b, witness=replace(b.witness, native="a"*64))
    else:
        b.authority.stop(b.grant, "retired")
    before = b.audit.path.read_bytes()
    with launch(b) as client:
        client.headers.update(headers["chosen"])
        assert client.get(PAGE).status_code in (403, 404)
        assert client.post(POST, json=mark).status_code in (400, 403)
    assert before == b.audit.path.read_bytes()


def test_revoke_after_insert_rolls_back(ready, monkeypatch):
    b, _, _, enabled, _ = ready
    before = b.audit.path.read_bytes()
    view = b.page(0, lambda: True)["frames"][0]["assisted"]
    original = ReviewAudit._read

    def withdraw(self, db, binding):
        result = original(self, db, binding)
        if result[1]:
            enabled[0] = False
        return result

    monkeypatch.setattr(ReviewAudit, "_read", withdraw)
    with pytest.raises(PermissionError):
        b.audit.save(b, dict(index=0, stamp=view["stamp"], choice="inspect"), lambda: True)
    assert b.audit.path.read_bytes() == before


def test_mobile_review_after_reopen(journal_run, tmp_path):  # noqa: F811
    run, launch, headers, calls, _ = journal_run
    binding = run("mobile")
    audit = ReviewAudit(tmp_path / "mobile.db", b"v"*32, lambda: True)
    audit.provision(binding.reviewer, binding.witness, allowed=lambda: True)
    b = replace(binding, audit=audit)
    with launch(b) as client:
        client.headers.update(headers["chosen"])
        frame = client.get(PAGE).json()["frames"][3]
        assert frame["pts"] == "10800"
        mark = dict(index=3, stamp=frame["assisted"]["stamp"], choice="uncertain")
        assert client.post(POST, json=mark).status_code == 200
    with launch(replace(b, audit=replace(audit))) as client:
        frame = client.get(PAGE, headers=headers["chosen"]).json()["frames"][3]
        assert frame["assisted"]["choice"] == "uncertain"
    assert calls == list(range(6))
