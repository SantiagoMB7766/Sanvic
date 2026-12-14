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


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX session lease")
def test_studio_recovers_only_marked_dead_session(tmp_path):
    from pathlib import Path

    untouched = tmp_path / "studio-v1-unmarked"
    untouched.mkdir(mode=0o700)
    with studio.workspace_for(tmp_path) as live:
        dead = Path(subprocess.check_output([
            sys.executable, "-c", "from tools.studio import workspace_for, Path, os, sys\n"
            "with workspace_for(Path(sys.argv[1])) as d:\n"
            " (Path(d)/'access.json').write_text('dummy')\n"
            " print(d, flush=True)\n os._exit(0)", str(tmp_path),
        ], text=True).strip())
        assert (dead / "access.json").is_file()
        (tmp_path / "studio-v1-link").symlink_to(untouched)
        with studio.workspace_for(tmp_path):
            assert not dead.exists()
            assert Path(live).is_dir() and untouched.is_dir()
            assert (tmp_path / "studio-v1-link").is_symlink()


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
    import numpy as np
    from tools import action_dino_lab as lab

    frames = [dict(index=i, pts=str(i*40_000_000), edge="covered" if i else "start", status="ok")
              for i in range(50)]
    rows = lab.predict(dict(frames=frames, session="generated-v4", duration=2_000_000_000),
                       lambda f: np.array([4., 0., 0.] if f["index"] < 11 else [0., 4., 0.]),
                       np.eye(16, 3))
    rows[-2].update(rows.pop())
    for row in rows:
        row.update(jpeg="generated", boxes=[])
    result = rows[11]["result"]
    action = result["run"]["action"]
    output = dict(rows=rows, model="a"*64, profile=local.profile_id("90,200"), cpu=0, load=0,
                  inference=0, encoding=0, stages={})
    for obj, key, bad in [
        *((action, "label", value) for value in (-1, False, 0., 2)),
        (action["confirmation"], "timestamp_ns", "360000001"), (action["first"], "frame_index", 5),
        (result["run"]["last"], "session_id", "other"), (result, "block_index", 1),
        (result, "end_ns", "480000000"), (rows[-1], "eof", None), (rows[8], "decision", "place"),
    ]:
        with monkeypatch.context() as patch:
            patch.setitem(obj, key, bad)
            with pytest.raises(ValueError):
                local.closures(output, "90,200")
    with pytest.raises(ValueError):
        local.closures(output, "91,200")
    other = dict(output, profile=local.profile_id("91,200"))
    assert local.closures(other, "91,200")[0].event_id != local.closures(output, "90,200")[0].event_id
    sources = [["a"*64, "b"*64]]
    bound = dict(output, sources=sources, profile=local.profile_id("90,200", sources))
    initial = local.validated(bound, "90,200", extended=True)[0].event_id
    for column in (0, 1):
        sources[0][column] = "c"*64
        with pytest.raises(ValueError):
            local.closures(bound, "90,200")
        bound["profile"] = local.profile_id("90,200", sources)
        assert local.closures(bound, "90,200")[0].event_id != initial

    async def predict(_, script, base, source):
        assert source is None
        assert base == "90,200"
        return output

    monkeypatch.setattr(studio, "generated_v4", predict)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["X-Generated-Base"] = "90,200"
        api.headers["Authorization"] = "Bearer " + tokens["reader"]
        assert "drawing" not in api.get("/studio/models").json()
        assert api.get("/studio/history-0").status_code == 403
        assert api.post("/studio/revoke-" + "0"*64).status_code == 403
        assert api.post("/studio/V4").status_code == 403
        api.headers["Authorization"] = "Bearer " + tokens["reviewer"]
        assert api.get("/studio/V4").status_code == 405
        job = "a0000000-0000-4000-8000-000000000001"
        def check_job(path):
            for values in ([], [""], ["-"*36], [job.upper()], [job, job]):
                assert api.post(path, headers=[("X-Studio-Job", v) for v in values]).status_code == 400
        check_job("/studio/V4")
        check_job("/studio/cancel")
        api.headers["X-Studio-Job"] = job
        for bad in ("", "12,0", "180,100", "../file", "91,100,2"):
            assert api.post("/studio/V4", headers={"X-Generated-Base": bad}).status_code == 400
        rows[1]["pts"] = "0"
        assert api.post("/studio/V4").json() == {"error": "resource"}
        assert not api.get("/api/v1/action-alerts").json()["items"]
        rows[1]["pts"] = "40000000"
        with monkeypatch.context() as patch:
            patch.setitem(rows[-1], "jpeg", None)
            assert api.post("/studio/V4").json() == {"error": "resource"}
            assert not api.get("/api/v1/action-alerts").json()["items"]
        # Simulate a crash after API admission, before the archive acknowledges it.
        with monkeypatch.context() as patch:
            def interrupted(*args):
                raise OSError("interrupted")

            patch.setattr(studio.studio_history, "complete", interrupted)
            assert api.post("/studio/V4").json() == {"error": "resource"}
        pending = api.get("/studio/history-0").json()["runs"][0]
        assert not pending["delivered"]
        retry = f"/studio/resume-{pending['id']}-{pending['key']}"
        del api.headers["X-Studio-Job"]
        check_job(retry)
        api.headers["X-Studio-Job"] = job
        assert api.get(retry).status_code == 405
        assert api.post(retry, headers={"Authorization": "Bearer " + tokens["reader"]}).status_code == 403
        assert api.post(retry).json() == {"delivered": True}
        assert api.post(retry).status_code == 404
        for _ in range(2):
            assert len(api.post("/studio/V4").text.splitlines()) == 52
            items = api.get("/api/v1/action-alerts").json()["items"]
            assert len(items) == 1 and items[0]["event"]["end_ns"] == "440000000"
        history = api.get("/studio/history-0").json()
        assert history["total"] == 3 and history["unique"] == 1
        assert all(r["delivered"] for r in history["runs"])
        key = history["runs"][0]["key"]
        event = "/studio/event-" + items[0]["event_id"]
        assert api.get(event).json()["events"] == [items[0]["event"]]
        assert api.get("/studio/revoke-" + key).status_code == 405
        assert api.post("/studio/revoke-" + key).status_code == 200
        assert api.get(event).status_code == 404
        assert api.get("/api/v1/action-alerts").json()["items"] == items

        # A real ASGI disconnect becomes visible during the first internal POST.
        # A later explicit retry must preserve its acknowledgement and deliver the second.
        import asyncio
        if sys.version_info >= (3, 11):
            import httpx2
        else:
            import httpx as httpx2

        two = lab.predict(dict(frames=frames, session="generated-v4", duration=2_000_000_000),
                          lambda f: np.eye(3)[min(2, f["index"]//14)]*4, np.eye(16, 3))
        two[-2].update(two.pop())
        for row in two:
            row.update(jpeg="generated", boxes=[])
        live = dict(output, rows=two)
        events = local.closures(live, "90,200")
        assert len(events) == 2
        archive = settings.db_path.with_suffix(".drawings.db")
        run = studio.studio_history.save(archive, live, "90,200", events, 1)
        saved = api.get("/studio/history-0").json()["runs"][0]
        path = f"/studio/resume-{run}-{saved['key']}"
        posts = []
        disconnected = asyncio.Event()
        post = httpx2.AsyncClient.post

        async def record(client, url, **kwargs):
            posts.append(url)
            disconnected.set()
            return await post(client, url, **kwargs)

        async def receive():
            await disconnected.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            pass

        with monkeypatch.context() as patch:
            patch.setattr(httpx2.AsyncClient, "post", record)

            def resume(channel):
                scope = dict(type="http", asgi={"version": "3.0", "spec_version": "2.4"},
                             method="POST", path=path, query_string=b"", scheme="http",
                             http_version="1.1", client=("127.0.0.1", 1234),
                             headers=[(k.encode(), v.encode()) for k, v in api.headers.items()]
                             + [(b"host", b"127.0.0.1")])
                api.portal.call(app, scope, channel, send)

            for with_body in (True, False):
                queue = asyncio.Queue()
                if with_body:
                    queue.put_nowait({"type": "http.request", "body": b"", "more_body": False})
                queue.put_nowait({"type": "http.disconnect"})
                resume(queue.get)
                assert queue.empty()
                assert posts == []
                assert not api.get("/studio/history-0").json()["runs"][0]["delivered"]
                assert len(api.get("/api/v1/action-alerts").json()["items"]) == 1
            resume(receive)
        assert posts == ["/api/v1/action-events"]
        assert not api.get("/studio/history-0").json()["runs"][0]["delivered"]
        assert len(api.get("/api/v1/action-alerts").json()["items"]) == 2
        assert api.post(path).json() == {"delivered": True}
        assert len(api.get("/api/v1/action-alerts").json()["items"]) == 3


def test_catalog_binds_worker_derivatives_and_every_jpeg():
    from hashlib import sha256

    sources = [["a"*64, "b"*64], ["a"*64, "c"*64]]
    catalog = local.Drawing("a"*64, [], sources, [sha256(v).digest() for v in (b"first", b"second")])
    output = dict(model="d"*64, sources=sources, rows=[dict(jpeg="first"), dict(jpeg="second")])
    catalog.verify(output, "d"*64)
    for bad in (dict(model="e"*64), dict(sources=sources[::-1]), dict(rows=output["rows"][:1]),
                dict(rows=[output["rows"][0], dict(jpeg="changed")])):
        with pytest.raises(ValueError):
            catalog.verify({**output, **bad}, "d"*64)


def test_drawing_archive_expiry_does_not_remove_newer_repeat(tmp_path, monkeypatch):
    from tools import studio_history

    path = tmp_path / "drawing.db"
    live = dict(rows=[], model="m", profile="p", cpu=0, stages={}, load=0)
    monkeypatch.setattr(time, "time", lambda: 10)
    studio_history.save(path, live, "90,200", [], 1)
    monkeypatch.setattr(time, "time", lambda: 15)
    studio_history.save(path, live, "90,200", [], 1)
    key = studio_history.history(path, 10)["runs"][0]["key"]
    studio_history.expire(path, 5)
    assert studio_history.history(path, 10)["total"] == 1
    assert studio_history.load(path, key, False)
    monkeypatch.setattr(time, "time", lambda: 20)
    studio_history.expire(path, 5)
    assert studio_history.load(path, key, False) is None
