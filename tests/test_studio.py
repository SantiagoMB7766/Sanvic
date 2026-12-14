import json

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from sanvic.backend.api import create_app
from sanvic.backend.config import Settings
from tools.studio import attach
from tools.studio_engine import associated, decode_example, fixture, make_example, original


def test_studio_scope_and_recovery(tmp_path):
    import subprocess
    import sys

    credentials = tmp_path / "credentials.json"
    tokens = json.loads(subprocess.check_output([
        sys.executable, "-m", "sanvic.backend", "provision", "--credentials", str(credentials),
        "--identity", "reader:reader", "--identity", "audit:admin",
    ]))
    settings = Settings(tmp_path / "review.db", credentials)
    app = create_app(settings)
    (tmp_path / "nanodet_m.onnx").write_bytes(b"broken")
    attach(app, settings, tmp_path, None)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        assert api.get("/studio/Video").status_code == 401
        api.headers["Authorization"] = "Bearer " + tokens["audit"]
        assert api.get("/studio/models").status_code == 403
        api.headers["Authorization"] = "Bearer " + tokens["reader"]
        assert api.get("/studio/models", headers={"Host": "invalid.example"}).status_code == 400
        assert api.get("/studio/models").json()["profiles"] == {"NanoDet": "Incompatible", "YOLOX-S": "Ausente"}
        assert api.get("/studio/webcam").status_code == 404
        assert api.get("/studio/Video?speed=0").status_code == 400
        assert api.get("/studio/cancel").status_code == 405
        assert api.post("/studio/Video").status_code == 405
        for profile in ("DINO", "YOLOX-S", "NanoDet"):
            assert api.get("/studio/" + profile).json() == {"error": "resource"}
        result = api.get("/studio/Video")
        assert result.headers["cache-control"] == "no-store"
        header, *frames, cost = map(json.loads, result.text.splitlines())
        assert len(frames) == header["count"] == 50
        assert frames[-1]["pts"] == "1960000000"
        assert not any(row["boxes"] for row in frames)
        assert cost["inference"] == 0


def test_generated_template_displacement():
    frames = list(associated())
    assert frames[0][2]["reason"] == "initial"
    assert len(frames) == 50
    assert frames[5][2]["box"][0] > frames[0][2]["box"][0]
    assert frames[5][2]["reason"] == "visual_candidate"


def test_generated_source_rejects_replaced_video_before_decode(tmp_path):
    (tmp_path / "c3.avi").write_bytes(b"RIFF")
    with pytest.raises(ValueError, match="Wrong video"):
        next(original(tmp_path))


def test_vfr_schedule_and_modified_file(tmp_path):
    from importlib.util import find_spec

    if not find_spec("av"):
        pytest.skip("Optional PyAV required")
    example = make_example(tmp_path)
    rows = decode_example(example)
    meta = next(rows)
    assert meta["pts"][:3] == [0, 50_000_000, 80_000_000]
    assert [t for t, _ in rows] == meta["pts"]
    example[0].write_bytes(b"replaced")
    with pytest.raises(ValueError, match="changed"):
        next(decode_example(example))


def test_untrusted_manifest_never_resolves_pixels(tmp_path):
    (tmp_path / "batch").mkdir()
    (tmp_path / "batch/clips.json").write_text("[]")
    with pytest.raises(ValueError, match="Invalid generated"):
        fixture(tmp_path)
