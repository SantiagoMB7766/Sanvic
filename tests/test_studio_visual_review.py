"""Authenticated review of a generated, verified SQLite delivery."""

from contextlib import closing
from dataclasses import replace
import json
import sqlite3
from time import monotonic

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sanvic.backend.api import create_app
from sanvic.backend.auth import new_credential
from sanvic.backend.config import Settings
from tools.studio import attach
from tools.studio_visual_review import VisualReview
from tools.visual_delivery import deliver
from test_visual_delivery import recorded


@pytest.fixture
def host(tmp_path):
    payload, profile, witness, _ = recorded(tmp_path)
    archive = tmp_path / "verified #1.db"
    with closing(sqlite3.connect(archive)) as db:
        assert deliver(db, payload, profile, witness, permitted=lambda: True)
    settings = Settings(tmp_path / "review.db", tmp_path / "credentials.json")
    headers, records = {}, []
    for name, role in (("chosen", "reviewer"), ("other", "reviewer"), ("reader", "reader")):
        token, credential = new_credential(name, role, 600)
        headers[name] = {"Authorization": "Bearer " + token}
        records.append(dict(credential.model_dump(), token_sha256=credential.token_sha256.get_secret_value()))
    settings.credentials_path.write_text(json.dumps(records))
    settings.credentials_path.chmod(0o600)
    grant = VisualReview(archive, profile, witness, "chosen", monotonic()+60, lambda: True)

    def launch(binding):
        app = create_app(settings)
        attach(app, settings, tmp_path, None, visual_review=binding)
        return TestClient(app, base_url="http://127.0.0.1")

    return launch, grant, headers


def test_bound_reviewer_reads_projection_only(host):
    launch, grant, headers = host
    before = grant.database.read_bytes()
    with launch(grant) as client:
        assert client.get("/studio/visual-page-0").status_code == 401
        for name in ("other", "reader"):
            assert "visualReview" not in client.get("/studio/models", headers=headers[name]).json()
            for path in ("visual-live", "visual-page-0"):
                assert client.get("/studio/"+path, headers=headers[name]).status_code == 403
        client.headers.update(headers["chosen"])
        assert client.get("/studio/models").json()["visualReview"] is True
        assert client.get("/studio/visual-live").json() == {"active": True}
        result = client.get("/studio/visual-page-0?speed=1")
        assert result.headers["cache-control"] == "no-store"
        assert result.json()["physical"] == "abstain"
        assert [f["pts"] for f in result.json()["frames"]] == ["0", "24", "48"]
        assert grant.witness.attempt not in result.text and "pixels" not in result.text
        assert client.post("/studio/visual-page-0").status_code == 405
        for suffix in ("-1", "00", "1", "128", "other"):
            assert client.get("/studio/visual-page-"+suffix).status_code == 404
    assert grant.database.read_bytes() == before


def test_denial_expiry_revocation_and_missing_file(host):
    launch, grant, headers = host
    def unavailable():
        raise OSError("private details")
    for binding in (None, replace(grant, expires=0), replace(grant, permitted=lambda: 1),
                    replace(grant, permitted=unavailable)):
        with launch(binding) as client:
            client.headers.update(headers["chosen"])
            assert "visualReview" not in client.get("/studio/models").json()
            assert client.get("/studio/visual-live").status_code == 403
            assert client.get("/studio/visual-page-0").status_code == 403
    grant.database.unlink()
    with launch(grant) as client:
        assert client.get("/studio/visual-page-0", headers=headers["chosen"]).status_code == 404
        assert not grant.database.exists()


def test_revoke_after_sql_read_before_response(host, monkeypatch):
    launch, grant, headers = host
    live = True
    original = VisualReview.page
    def revoke(self, start, allowed):
        nonlocal live
        page = original(self, start, allowed)
        live = False
        return page
    monkeypatch.setattr(VisualReview, "page", revoke)
    with launch(replace(grant, permitted=lambda: live)) as client:
        client.headers.update(headers["chosen"])
        result = client.get("/studio/visual-page-0")
        assert result.status_code == 403 and "frames" not in result.text
        assert client.get("/studio/visual-live").status_code == 403


def test_contact_is_bound_to_attempt_and_has_a_separate_live_gate(host):
    from tools.contact_review import ContactReview
    from tools.contact_transition_lab import DiagnosticReport, EvidenceRun

    launch, grant, headers = host
    live = [True]
    run = EvidenceRun(0, 2, 0, 80000000, 1, "unknown", "missing_witness", None)
    report = DiagnosticReport(grant.profile.clip, 3, 0, 0, 0, 3, (), (run,))
    contact = ContactReview(grant.witness, grant.reviewer, report, lambda: live[0])
    path = "/studio/visual-page-0"
    for wrong in (replace(contact, reviewer="other"),
                  replace(contact, witness=replace(grant.witness, native="e"*64)),
                  replace(contact, permitted=lambda: 1)):
        with launch(replace(grant, contact=wrong)) as client:
            assert client.get(path, headers=headers["chosen"]).status_code == 403
    with launch(replace(grant, contact=contact)) as client:
        client.headers.update(headers["chosen"])
        response = client.get(path)
        assert response.headers["cache-control"] == "no-store"
        page = response.json()
        assert page["physical"] == "abstain"
        assert page["frames"][0]["contact_lab"] == dict(
            first=0, last=2, reason="missing_witness", state="unknown", cut=None)
        assert grant.witness.native not in response.text
        live[0] = False
        for route in (path, "/studio/visual-live"):
            assert client.get(route).status_code == 403

def test_partial_projection_is_optional_bound_and_revocable(host):
    from sanvic.offline_bottle_tracking import PartialSupport
    from sanvic.temporal import ObservationRef
    from tools.partial_review import PartialReview

    launch, grant, headers = host
    live = [True]
    region = PartialSupport(ObservationRef(grant.profile.clip, 40_000_000, 1), "top",
                            ((20., 30.), (49., 31.), (48., 50.), (19., 49.)), .9, .2)
    partial = PartialReview(grant.profile, grant.witness, grant.reviewer, (region,), lambda: live[0])
    path = "/studio/visual-page-0"
    with launch(grant) as client:
        assert "partial_diagnostics" not in client.get(path, headers=headers["chosen"]).json()
    for wrong in (replace(partial, reviewer="other"),
                  replace(partial, witness=replace(grant.witness, native="e"*64)),
                  replace(partial, permitted=lambda: 1)):
        with launch(replace(grant, partial=wrong)) as client:
            assert client.get(path, headers=headers["chosen"]).status_code == 403
    with launch(replace(grant, partial=partial)) as client:
        response = client.get(path, headers=headers["chosen"])
        data = response.json()
        assert response.headers["cache-control"] == "no-store"
        assert data["physical"] == "abstain" and data["partial_diagnostics"] is True
        assert data["frames"][1]["partial_lab"]["corners"] == [list(p) for p in region.corners]
        assert "partial_lab" not in data["frames"][0]
        assert "contact_lab" not in data["frames"][1]
        assert grant.witness.attempt not in response.text and "pixels" not in response.text
        live[0] = False
        for route in (path, "/studio/visual-live"):
            denied = client.get(route, headers=headers["chosen"])
            assert denied.status_code == 403 and "partial_lab" not in denied.text
