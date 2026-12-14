import json
import subprocess
import sys
import time

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sanvic.backend.api import create_app
from sanvic.backend.config import Settings
from tools import studio, studio_local as local


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX drawing process")
def test_drawing_denied_for_other_principal_expiry_substitution_and_link(tmp_path):
    from hashlib import sha256

    tmp_path.chmod(0o700)
    path = tmp_path / "drawing.mp4"
    path.write_bytes(b"generated")
    path.chmod(0o600)
    digest = sha256(path.read_bytes()).hexdigest()
    grant = local.DrawingGrant(digest, time.monotonic()+60)
    with pytest.raises(ValueError):
        local.verified_copy(tmp_path, grant, "reader")
    with pytest.raises(ValueError):
        local.verified_copy(tmp_path, local.DrawingGrant(digest, 0), "reviewer")
    original = path.rename(tmp_path / "other")
    path.symlink_to(original)
    with pytest.raises(ValueError):
        local.verified_copy(tmp_path, grant, "reviewer")
    path.unlink()
    path.write_bytes(b"substitute")
    path.chmod(0o600)
    with pytest.raises(ValueError):
        local.verified_copy(tmp_path, grant, "reviewer")
    assert not (tmp_path / "verified.mp4").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX drawing process")
def test_generated_two_parts_and_exact_seam(tmp_path):
    pytest.importorskip("av")
    tmp_path.chmod(0o700)
    seen = []
    for path, mapping in local.prepared(tmp_path, 265):
        assert path.is_file()
        seen.extend(mapping["pts"])
    assert not path.exists()
    assert seen == [str(i*40_000_000) for i in range(265)]


def test_generated_v4_scope_clock_eof_and_idempotent_delivery(tmp_path, monkeypatch):
    credentials = tmp_path / "credentials.json"
    tokens = json.loads(subprocess.check_output([
        sys.executable, "-m", "sanvic.backend", "provision", "--credentials", str(credentials),
        "--identity", "reader:reader", "--identity", "reviewer:reviewer", "--identity", "writer:ingest",
    ]))
    settings = Settings(tmp_path / "review.db", credentials, action_contexts=((local.CLIP, local.CONTEXT),))
    app = create_app(settings)
    monkeypatch.setattr(local, "preview", lambda: "generated")
    monkeypatch.setattr(studio, "inventory", lambda *_: {})
    studio.attach(app, settings, tmp_path, tmp_path, (tmp_path, tmp_path), v4=tmp_path, writer=tokens["writer"])
    rows = [dict(index=i, pts=str(i*40_000_000)) for i in range(50)]
    action = dict(label=0, first=dict(timestamp_ns="160000000"), confirmation=dict(timestamp_ns="360000000"))
    run = dict(action=action, last=dict(timestamp_ns="400000000"), reason="change")
    rows[11]["result"] = dict(run=run, end_ns="440000000", block_index=0)
    rows[-1]["eof"] = dict(run=run, end_ns=None)

    async def predict(_, script, base):
        assert base == "90,200"
        return dict(rows=rows, model="a"*64, profile="b"*64, cpu=0, load=0, inference=0, encoding=0, stages={})

    monkeypatch.setattr(studio, "generated_v4", predict)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["X-Generated-Base"] = "90,200"
        api.headers["Authorization"] = "Bearer " + tokens["reader"]
        assert "drawing" not in api.get("/studio/models").json()
        assert api.post("/studio/V4").status_code == 403
        api.headers["Authorization"] = "Bearer " + tokens["reviewer"]
        assert api.get("/studio/V4").status_code == 405
        for bad in ("", "12,0", "180,100", "../file", "91,100,2"):
            assert api.post("/studio/V4", headers={"X-Generated-Base": bad}).status_code == 400
        rows[1]["pts"] = "0"
        assert api.post("/studio/V4").json() == {"error": "resource"}
        assert not api.get("/api/v1/action-alerts").json()["items"]
        rows[1]["pts"] = "40000000"
        for _ in range(2):
            assert len(api.post("/studio/V4").text.splitlines()) == 52
            items = api.get("/api/v1/action-alerts").json()["items"]
            assert len(items) == 1 and items[0]["event"]["end_ns"] == "440000000"
