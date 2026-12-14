import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from tools.studio import neural


@pytest.mark.parametrize("during_start", [True, False])
def test_cancel_reaps_child(monkeypatch, tmp_path, during_start):
    async def exercise():
        spawn = asyncio.create_subprocess_exec
        ready = asyncio.Event()
        release = asyncio.Event()
        children = []

        async def delayed(*args, **kwargs):
            child = await spawn(sys.executable, "-c", "import time; time.sleep(20)", **kwargs)
            children.append(child)
            ready.set()
            if during_start:
                await release.wait()
            return child

        monkeypatch.setattr(asyncio, "create_subprocess_exec", delayed)
        task = asyncio.create_task(neural(Path(sys.executable), tmp_path, tmp_path))
        try:
            await asyncio.wait_for(ready.wait(), 5)
            task.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 5)
            assert children[0].returncode is not None
        finally:
            for child in children:
                if child.returncode is None:
                    child.kill()
                    await child.wait()

    asyncio.run(exercise())


def test_partial_analysis_releases_detector(monkeypatch, tmp_path):
    import weakref

    from tools.studio_engine import MODELS, analyse

    class Detector:
        def __init__(self, path):
            refs.append(weakref.ref(self))

        def metadata(self):
            return {"load_wall_seconds": 0}

        def detect(self, frame):
            return []

    refs = []
    monkeypatch.setitem(MODELS, "NanoDet", ("fake", None, Detector))
    for _ in range(2):
        rows = analyse("NanoDet", tmp_path, None)
        next(rows)
        assert next(rows)["index"] == 0
        assert refs[-1]() is not None
        rows.close()
        assert refs[-1]() is None


@pytest.mark.parametrize("profile", ["V4", "DINO-CPU"])
def test_expiry_stops_live_inference_and_releases_slot(tmp_path, monkeypatch, profile):
    """Expire the reviewer after spawning a real child; never wait for its result."""
    import json
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from sanvic.backend import auth
    from sanvic.backend.api import create_app
    from sanvic.backend.config import Settings
    from tools import studio

    token, reviewer = auth.new_credential("reviewer", "reviewer", 60)
    second, reader = auth.new_credential("reader", "reader", 3600)
    credentials = tmp_path / "credentials.json"
    credentials.write_text(json.dumps([
        {**c.model_dump(), "token_sha256": c.token_sha256.get_secret_value()}
        for c in (reviewer, reader)
    ]))
    settings = Settings(tmp_path / "review.db", credentials,
                        action_contexts=((studio.studio_local.CLIP, studio.studio_local.CONTEXT),))
    clock = [reviewer.expires_at_s - 60]
    monkeypatch.setattr(auth, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(studio, "time", lambda: clock[0])
    monkeypatch.setattr(studio, "inventory", lambda *_: {"DINO-CPU": "Validar al ejecutar"})
    monkeypatch.setattr(studio.studio_local, "preview", lambda: "generated")
    app = create_app(settings)
    studio.attach(app, settings, tmp_path, tmp_path, (tmp_path, tmp_path), v4=tmp_path, writer="unused")
    spawn = asyncio.create_subprocess_exec
    children = []

    async def expire_after_spawn(*args, **kwargs):
        child = await spawn(sys.executable, "-c", "import time; time.sleep(2)", **kwargs)
        children.append(child)
        clock[0] = reviewer.expires_at_s
        return child

    monkeypatch.setattr(asyncio, "create_subprocess_exec", expire_after_spawn)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        headers = {"Authorization": "Bearer " + token, "X-Generated-Base": "90,200",
                   "X-Studio-Job": "a0000000-0000-4000-8000-000000000001"}
        response = api.request("POST" if profile == "V4" else "GET", "/studio/" + profile, headers=headers)
        assert len(children) == 1 and children[0].returncode not in (None, 0)
        assert response.status_code == 200 and not response.content
        assert api.get("/studio/models", headers=headers).status_code == 401
        assert not settings.db_path.with_suffix(".drawings.db").exists()
        api.headers["Authorization"] = "Bearer " + second
        assert not api.get("/api/v1/action-alerts").json()["items"]
        assert json.loads(api.get("/studio/Video").text.splitlines()[-2])["index"] == 49


@pytest.mark.parametrize("before_start", [True, False])
def test_expiry_before_stream_or_between_frames(tmp_path, monkeypatch, before_start):
    import json
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from sanvic.backend import auth
    from sanvic.backend.api import create_app
    from sanvic.backend.config import Settings
    from tools import studio

    token, reader = auth.new_credential("reader", "reader", 60)
    credentials = tmp_path / "credentials.json"
    credentials.write_text(json.dumps([{**reader.model_dump(), "token_sha256": reader.token_sha256.get_secret_value()}]))
    settings = Settings(tmp_path / "review.db", credentials)
    clock = [reader.expires_at_s - 60]
    monkeypatch.setattr(auth, "time", SimpleNamespace(time=lambda: clock[0]))
    app = create_app(settings)
    studio.attach(app, settings, tmp_path, None)
    started = []

    def frames(*args):
        started.append(True)
        yield {"index": 0}
        clock[0] = reader.expires_at_s
        yield {"index": 1}

    monkeypatch.setattr(studio, "analyse", frames)
    original = studio.StreamingResponse

    def handoff(*args, **kwargs):
        if before_start:
            clock[0] = reader.expires_at_s
        return original(*args, **kwargs)

    monkeypatch.setattr(studio, "StreamingResponse", handoff)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        response = api.get("/studio/Video", headers={"Authorization": "Bearer " + token})
        assert response.status_code == 200
        assert started == ([] if before_start else [True])
        assert list(map(json.loads, response.text.splitlines())) == ([] if before_start else [{"index": 0}])
