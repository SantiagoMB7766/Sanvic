"""Host boundaries with temporary credentials, real SQLite and disposable children."""

import asyncio
from hashlib import sha256
import json
import os
import sqlite3
from time import time
from uuid import uuid4

import pytest

from tools import mvp16, studio_jobs

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX lab")


def host(tmp_path):
    idle = asyncio.Event()
    idle.set()
    # A non-responsive process must not retain the shared inference slot.
    script = tmp_path / "blocked"
    script.write_text("#!/bin/sh\nexec /bin/sleep 60\n")
    script.chmod(0o700)
    return studio_jobs.Jobs(tmp_path / "state", tmp_path, (script, script), script, "test", idle)


def seed(db):
    created = time()
    key = mvp16.grant(db, "a", "source", "recipe", 600, created+120)
    db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), "a", created, key))
    return key


def test_slot_credential_and_cancel(tmp_path):
    async def scenario():
        jobs = host(tmp_path)
        async with jobs.lifespan():
            with pytest.raises(BlockingIOError):
                async with host(tmp_path).lifespan():
                    pytest.fail("Two hosts acquired the same state")
            valid = True

            async def call(command, token="one"):
                return await jobs.command(command, "a", token, lambda: valid)

            start = dict(op="start", count=600, nonce=str(uuid4()))
            with pytest.raises(ValueError):
                await call(dict(start, source="camera"))
            first = (await call(start))["active"]["attempt"]
            with pytest.raises(BlockingIOError):
                await call(start)
            with pytest.raises(PermissionError):
                await call(dict(op="list"), "other")
            assert (await call(dict(op="pause", attempt=first)))["active"]["state"] == "pausing"
            cancel = dict(op="cancel", attempt=first)
            with pytest.raises(PermissionError):
                await call(cancel, "other")
            assert not (await asyncio.wait_for(call(cancel), 3))["active"]
            with pytest.raises(PermissionError):
                await call(cancel)
            with pytest.raises(sqlite3.IntegrityError):
                await call(start)
            second = (await call(dict(start, nonce=str(uuid4()))))["active"]
            assert second["attempt"] != first
            with pytest.raises(PermissionError):
                await call(cancel)
            valid = False
            await asyncio.wait_for(jobs.idle.wait(), 3)
            assert not jobs.active
            with pytest.raises(PermissionError):
                await call(dict(op="list"))

    asyncio.run(scenario())


def test_reboot_tombstone_and_identity(tmp_path, monkeypatch):
    async def scenario():
        jobs = host(tmp_path)
        async with jobs.lifespan():
            key = seed(jobs.db)
            other = seed_with_other_revision(jobs.db)
        async with jobs.lifespan():
            async def call(data, owner="a"):
                return await jobs.command(data, owner, "new-session", lambda: True)

            assert len((await call(dict(op="list")))["jobs"]) == 2
            assert not (await call(dict(op="list"), "b"))["jobs"]
            target = dict(id=key, attempt=None)
            with pytest.raises(PermissionError):
                await call(dict(op="delete", **target), "b")
            with pytest.raises(PermissionError):
                await call(dict(op="resume", id=key, attempt="stale"))
            await call(dict(op="resume", **target))
            await call(dict(op="revoke", id=key, attempt=jobs.active.id))
            assert jobs.idle.is_set()
            with pytest.raises(PermissionError):
                await call(dict(op="resume", **target))
            assert [j["id"] for j in (await call(dict(op="list")))["jobs"]] == [other]
        monkeypatch.setattr(studio_jobs, "boot_id", lambda: "different-boot")
        async with jobs.lifespan():
            assert not (await call(dict(op="list")))["jobs"]
            with pytest.raises(PermissionError):
                await call(dict(op="resume", id=other, attempt=None))

    def seed_with_other_revision(db):
        created = time()
        key = mvp16.grant(db, "a", "source", "recipe", 600, created+100, revision=2)
        db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), "a", created, key))
        return key

    asyncio.run(scenario())


def test_http_command_boundary(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from sanvic.backend.auth import new_credential
    from tools import studio

    tokens, records = {}, []
    for role in ("reader", "reviewer"):
        tokens[role], c = new_credential(role, role, 600)
        records.append({**c.model_dump(), "token_sha256": c.token_sha256.get_secret_value()})
    credentials = tmp_path / "credentials.json"
    credentials.write_text(json.dumps(records))
    settings = studio.Settings(tmp_path / "studio.db", credentials)
    monkeypatch.setattr(studio.studio_local, "drawing_catalog", lambda _: {
        50: type("Preview", (), {"previews": ["drawing"]}), 265: type("Long", (), {"previews": []})})
    monkeypatch.setattr(studio.studio_local, "model_identity", lambda _: "fake")
    monkeypatch.setattr(studio_jobs, "verify_package", lambda _: None)
    for enabled in (False, True):
        app = studio.create_app(settings)
        studio.attach(app, settings, tmp_path, None, (credentials, credentials),
                      v4=tmp_path / "visual_adapter.py", writer="internal", generated_jobs=enabled)
        with TestClient(app, base_url="http://127.0.0.1") as api:
            path = "/studio/jobs"
            assert api.post(path, json={"op": "list"}).status_code == 401
            api.headers["Authorization"] = "Bearer " + tokens["reader"]
            assert api.post(path, json={"op": "list"}).status_code == 403
            api.headers["Authorization"] = "Bearer " + tokens["reviewer"]
            response = api.post(path, json={"op": "list"})
            if not enabled:
                assert response.status_code == 403
                continue
            assert response.json() == {"jobs": [], "active": None, "error": False}
            assert api.get(path).status_code == 405
            assert api.post(path, json={"op": "list", "source": "synthetic"}).status_code == 422
            assert api.post(path, json={"op": "a"*600}).status_code == 413
            assert api.post(path, content=b"{}").status_code == 415


def test_pinned_bundle(tmp_path, monkeypatch):
    adapter = tmp_path / "visual_adapter.py"
    (tmp_path / "fuente").mkdir()
    files = [adapter, tmp_path / "fuente/motion.py", tmp_path / "head-flowbase_strict.npz"]
    for path in files:
        path.write_bytes(path.name.encode())
    monkeypatch.delenv("SANVIC_LAB_PACKAGE", raising=False)
    with pytest.raises(ValueError):
        studio_jobs.verify_package(adapter)
    monkeypatch.setenv("SANVIC_LAB_PACKAGE", ":".join(sha256(p.read_bytes()).hexdigest() for p in files))
    studio_jobs.verify_package(adapter)
    files[1].write_bytes(b"other")
    with pytest.raises(ValueError):
        studio_jobs.verify_package(adapter)


def test_full_disk_preserves_prefix_and_first_review(tmp_path):
    """Constrain only this disposable SQLite file; never fill the real volume."""
    pytest.importorskip("av")
    from tools.mvp16_media import isolated

    class Worker:
        recipe = "storage-probe"

        def segment(self, mapping, frames, authorize):
            return dict(map=mapping, clocks=[list(c) for c, _ in frames], lost=0,
                        events=[{"action": "lift", "frame": mapping["first"], "end": mapping["first"]+1}],
                        padding="." * 65536)

    tmp_path.chmod(0o700)
    with isolated(600) as (_, stream):
        source = next(stream)[0]["original"]
    with mvp16.journal(tmp_path) as db:
        key = mvp16.grant(db, "a", source, Worker.recipe, 600, time()+120)

        def limit(*_):
            pages = db.execute("PRAGMA page_count").fetchone()[0]
            db.execute(f"PRAGMA max_page_count={pages}")

        with pytest.raises(sqlite3.OperationalError) as failure:
            mvp16.run(db, key, "a", Worker(), progress=limit)
        if hasattr(sqlite3, "SQLITE_FULL"):
            assert failure.value.sqlite_errorcode == sqlite3.SQLITE_FULL
        else:  # Python 3.10 does not expose SQLite result codes.
            assert "database or disk is full" in str(failure.value)
        assert mvp16.snapshot(db, key, "a")["processed"] == 256
    with mvp16.journal(tmp_path) as db:
        mvp16.run(db, key, "a", Worker(), resume_revision=0)
        assert mvp16.snapshot(db, key, "a")["processed"] == 600
        pos, index = studio_jobs.event_at(db, key, "a", 1)
        assert (pos, index) == (256, 0)
        for _ in range(2):
            mvp16.review(db, key, "a", pos, index, "uncertain", first_only=True)
        with pytest.raises(ValueError):
            mvp16.review(db, key, "a", pos, index, "confirm", first_only=True)
        assert mvp16.history(db, key, "a")[1] == [(256, 0, "uncertain")]
        mvp16.cleanup(db, (key, "a"))
        for table in ("parts", "reviews"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
