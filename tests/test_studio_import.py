"""Generated-only acceptance checks for local preparation."""
import asyncio
import os
from pathlib import Path
import uuid

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("av")
from fastapi.testclient import TestClient
from tools import studio

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX workspace")


@pytest.fixture
def lab(tmp_path):
    import json
    work = tmp_path / "session"
    work.mkdir(mode=0o700)
    from sanvic.backend.auth import new_credential

    tokens, records = {}, []
    for role in ("reader", "reviewer"):
        tokens[role], c = new_credential(role, role, 600)
        records.append({**c.model_dump(), "token_sha256": c.token_sha256.get_secret_value()})
    credentials = work / "credentials.json"
    credentials.write_text(json.dumps(records))
    settings = studio.Settings(tmp_path / "studio.db", credentials)
    app = studio.create_app(settings)
    studio.attach(app, settings, tmp_path, None, rehearse_import=True)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + tokens["reviewer"]
        yield api, work, tokens


def permission(example):
    return {"X-Studio-Job": str(uuid.uuid4()), "X-Generated-Source": example["digest"],
            "X-Studio-Purpose": "prepare-generated"}


def test_preparation_preserves_pts_without_history(lab):
    api, work, tokens = lab
    examples = api.get("/studio/models").json()["imports"]
    assert [row["count"] for row in examples] == [600, 1500]
    for entry in examples:
        headers = permission(entry)
        before = set(work.iterdir())
        response = api.post("/studio/prepare", headers=headers)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["count"] == entry["count"]
        assert len(result["segments"]) == entry["segments"]
        assert result["excludedNs"] == str(entry["segments"]*40_000_000)
        n = 0
        for part in result["segments"]:
            assert part["first"] == n and part["start"] == str(n*40_000_000)
            assert 0 < part["count"] <= 256
            n += part["count"]
            assert part["last"] == str((n-1)*40_000_000)
        assert n == entry["count"]
        assert set(work.iterdir()) == before
        assert api.post("/studio/prepare", headers=headers).status_code == 403
    assert not list(work.parent.glob("*.drawings.db"))


def test_reject_wrong_grant_and_substitution(lab):
    api, work, tokens = lab
    entry = api.get("/studio/models").json()["imports"][0]
    h = permission(entry)
    reader = {"Authorization": "Bearer " + tokens["reader"]}
    for mode in ("full", "camera"):
        assert api.post("/studio/prepare", headers={**h, "X-Studio-Sample": mode,
                        "X-Studio-Revision": "0"}).status_code == 403
    assert api.get("/studio/pulse-" + entry["digest"]).status_code == 403
    assert "imports" not in api.get("/studio/models", headers=reader).json()
    assert api.post("/studio/prepare", headers={**h, **reader}).status_code == 403
    assert api.get("/studio/prepare", headers=h).status_code == 405
    assert api.post("/studio/prepare").status_code == 400
    assert api.post("/studio/prepare", headers=h, content=b"untrusted").status_code == 403
    for name, value in [("X-Studio-Purpose", "private"), ("X-Generated-Source", "a"*64)]:
        assert api.post("/studio/prepare", headers={**h, name: value}).status_code == 403
        assert api.post("/studio/prepare", headers=[*h.items(), (name, value)]).status_code == 403
    assert api.post("/studio/cancel", headers=h).status_code == 200
    assert api.post("/studio/prepare", headers=h).status_code == 403
    source = work / "ensayo-600.mp4"
    source.rename(work / "old")
    source.symlink_to(work / "old")
    assert api.post("/studio/prepare", headers=permission(entry)).status_code == 422
    source.unlink()
    source.write_bytes((work / "old").read_bytes())
    source.chmod(0o600)
    assert api.post("/studio/prepare", headers=permission(entry)).status_code == 422


def test_revocation_is_scoped_and_cleanup_precedes_reuse(lab, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    api, work, tokens = lab
    entry = api.get("/studio/models").json()["imports"][0]
    h = permission(entry)
    started, stopped = Event(), Event()

    async def hold(python, args):
        assert (Path(args[2]) / "verified.mp4").exists()
        started.set()
        try:
            await asyncio.sleep(6)
        finally:
            stopped.set()

    before = set(work.iterdir())
    with monkeypatch.context() as patch, ThreadPoolExecutor(1) as pool:
        patch.setattr(studio, "worker", hold)
        job = pool.submit(api.post, "/studio/prepare", headers=h)
        assert started.wait(4)
        assert api.post("/studio/cancel", headers={**h, "Authorization": "Bearer "+tokens["reader"]}).is_success
        assert api.post("/studio/prepare", headers=permission(entry)).status_code == 409
        assert not stopped.is_set()
        assert api.post("/studio/cancel", headers=h).is_success
        assert job.result(timeout=3).status_code == 403
        assert stopped.is_set() and set(work.iterdir()) == before
    assert api.get("/studio/Video").is_success


def test_expired_permission_stops_before_reading_media(lab, monkeypatch):
    api, work, _ = lab
    entry = api.get("/studio/models").json()["imports"][0]
    before = set(work.iterdir())
    ticks = iter((0., 61.))
    monkeypatch.setattr(studio, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(studio.studio_import.Example, "stage", lambda *_: pytest.fail("expired grant"))
    assert api.post("/studio/prepare", headers=permission(entry)).status_code == 403
    assert set(work.iterdir()) == before


def test_rehearsal_off_by_default(tmp_path):
    import json
    from sanvic.backend.auth import new_credential

    token, c = new_credential("reviewer", "reviewer", 600)
    credentials = tmp_path / "credentials.json"
    credentials.write_text(json.dumps([{**c.model_dump(), "token_sha256": c.token_sha256.get_secret_value()}]))
    settings = studio.Settings(tmp_path / "studio.db", credentials)
    app = studio.create_app(settings)
    studio.attach(app, settings, tmp_path, None)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + token
        assert "imports" not in api.get("/studio/models").json()
        assert api.post("/studio/prepare", headers=permission({"digest": "a"*64})).status_code == 403


def test_cleanup_failure_blocks_next_preparation(lab, monkeypatch):
    from contextlib import contextmanager
    api, work, _ = lab
    entry = api.get("/studio/models").json()["imports"][0]

    @contextmanager
    def incomplete(*, dir):
        path = Path(dir) / "unfinished"
        path.mkdir(mode=0o700)
        yield str(path)
        raise OSError("cleanup failed")

    async def computed(*args):
        return {"count": 600}

    monkeypatch.setattr(studio, "TemporaryDirectory", incomplete)
    monkeypatch.setattr(studio, "worker", computed)
    assert api.post("/studio/prepare", headers=permission(entry)).status_code == 422
    assert (work / "unfinished").exists()
    assert api.post("/studio/prepare", headers=permission(entry)).status_code == 503


def test_disable_is_per_source_and_restore_invalidates_old_requests(lab):
    api, _, tokens = lab
    first, other = api.get("/studio/models").json()["imports"]
    h = {**permission(first), "X-Studio-Revision": "0"}
    assert api.post("/studio/disable", headers={**h, "Authorization": "Bearer "+tokens["reader"]}).status_code == 403
    assert api.post("/studio/disable", headers=h).json() == {"revision": 1}
    assert api.post("/studio/prepare", headers=permission(first)).status_code == 403
    assert api.post("/studio/prepare", headers={**permission(first), "X-Studio-Revision": "1"}).status_code == 403
    assert [v["revision"] for v in api.get("/studio/models").json()["imports"]] == [1, 0]
    assert api.post("/studio/restore", headers=h).status_code == 403
    assert api.post("/studio/restore", headers={**h, "X-Studio-Revision": "1"}).json() == {"revision": 2}
    assert api.post("/studio/prepare", headers=h).status_code == 403
    assert api.post("/studio/prepare", headers={**permission(first), "X-Studio-Revision": "2"}).is_success
    assert api.post("/studio/prepare", headers={**permission(other), "X-Studio-Sample": "V4"}).status_code == 403


def test_disable_during_work_does_not_revive_on_restore(lab, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    api, work, _ = lab
    first, other = api.get("/studio/models").json()["imports"]
    started = Event()

    async def hold(*args):
        started.set()
        await asyncio.sleep(10)

    monkeypatch.setattr(studio, "worker", hold)
    before = set(work.iterdir())
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(api.post, "/studio/prepare", headers=permission(first))
        assert started.wait(4)
        for entry in (other, first):
            assert not job.done()
            assert api.post("/studio/disable", headers={**permission(entry), "X-Studio-Revision": "0"}).is_success
        assert api.post("/studio/restore", headers={**permission(first), "X-Studio-Revision": "1"}).is_success
        assert job.result(timeout=3).status_code == 403
        assert set(work.iterdir()) == before


def test_segment_samples_have_local_clock_and_one_model(tmp_path, monkeypatch):
    import numpy as np
    from tools import dinov2_lab, studio_import
    calls = []

    class Model:
        def __init__(self, path, *, letterbox):
            assert letterbox
            calls.append(path)

        def extract(self, image):
            assert image.shape == (320, 180, 3)
            return np.array([0., 1.])

    monkeypatch.setattr(dinov2_lab, "DinoV2Embedding", Model)
    digest = studio.studio_local.generate(tmp_path / "verified.mp4", 600)
    result = studio_import.inspect(tmp_path, 600, digest, studio_import.sampler(tmp_path))
    assert calls == [tmp_path]
    assert [s["sample"] for s in result["segments"]] == [{"mode": "DINOv2", "frames": 25, "maxChange": 0.}] * 3


def test_v4_generated_contract_restarts_each_sample(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from tools import dinov2_lab, studio_import, studio_local

    bases = []

    def infer(model, params, frames, base, duration, times):
        bases.append(base)
        assert duration == 10**9
        rows = []
        for i, local, pixels, boundary in frames:
            row = dict(index=i, block=0, pts=str(local), boundary="start" if not i else None,
                       decision="warmup" if i < 4 else "background")
            if i >= 4:
                row["scores"] = [0., 0., 1.]
            rows.append(row)
        return [*rows, {"eof": None}]

    script = tmp_path / "visual_adapter.py"
    script.touch()
    script.with_name("head-flowbase_strict.npz").touch()
    monkeypatch.setitem(sys.modules, "visual_adapter", SimpleNamespace(
        __file__=str(script), weights=lambda: None, infer=infer))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(dinov2_lab, "DinoV2Embedding", lambda *a, **k: None)
    sample = studio_import.sampler(tmp_path, script, studio_local.model_identity(script))
    digest = studio_local.generate(tmp_path / "verified.mp4", 600)
    result = studio_import.inspect(tmp_path, 600, digest, sample)
    assert bases == [(90, 200), (90, 188), (90, 176)]
    assert [s["sample"] for s in result["segments"]] == [{"mode": "V4", "frames": 25, "scored": 21}] * 3
    script.write_text("changed")
    with pytest.raises(ValueError, match="Adapter changed"):
        studio_import.sampler(tmp_path, script, "old")


@pytest.mark.parametrize("case", [0, 1, 24, 25, "short", "pts", "decode", "interrupt", "dtype", "shape"])
def test_v4_consumption_independent_of_report(tmp_path, monkeypatch, case):
    import av
    from contextlib import contextmanager, nullcontext
    from fractions import Fraction
    import numpy as np
    import sys
    from types import SimpleNamespace
    from tools import dinov2_lab, studio_import, studio_local

    pixels = np.arange(320*192*3, dtype=np.uint8).reshape(320, 192, 3)[:, :180]
    delivered, closed, held = [], [], []

    def decode(video):
        for i in range(24 if case == "short" else 25):
            if case == "decode" and i == 2:
                raise OSError("decode failed")
            image = pixels.astype(float) if case == "dtype" else pixels
            yield SimpleNamespace(pts=0 if case == "pts" else i, time_base=Fraction(1, 25),
                                  to_ndarray=lambda format: image[:319] if case == "shape" else image)

    @contextmanager
    def opened(path):
        try:
            yield SimpleNamespace(decode=decode)
        finally:
            closed.append(path)

    def infer(model, params, frames, *args):
        held.append(frames)  # prevent implicit cleanup by reference counting
        for _ in range(case if isinstance(case, int) else 25):
            i, _, image, _ = next(frames)
            if case == "interrupt":
                raise asyncio.CancelledError
            delivered.append((i, image.flags.c_contiguous, np.array_equal(image, pixels)))
        return [dict(index=i, block=0, pts=str(i*studio_import.STEP_NS), boundary=None if i else "start",
                     **(dict(decision="background", scores=[0., 0., 1.]) if i >= 4 else dict(decision="warmup")))
                for i in range(25)] + [{"eof": None}]

    script = tmp_path / "visual_adapter.py"
    script.touch()
    script.with_name("head-flowbase_strict.npz").touch()
    monkeypatch.setitem(sys.modules, "visual_adapter", SimpleNamespace(
        __file__=str(script), weights=lambda: None, infer=infer))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(av, "open", opened)
    monkeypatch.setattr(dinov2_lab, "DinoV2Embedding", lambda *a, **k: None)
    sample = studio_import.sampler(tmp_path, script, studio_local.model_identity(script))
    error = {"decode": OSError, "interrupt": asyncio.CancelledError}.get(case, ValueError)
    with nullcontext() if case == 25 else pytest.raises(error):
        sample("drawing", dict(first=0, pts=[i*studio_import.STEP_NS for i in range(25)]))
        assert delivered == [(i, True, True) for i in range(25)]
    assert held[0].gi_frame is None
    assert closed == ([] if case == 0 else ["drawing"])


def test_full_decode_proves_tail_and_rejects_extra_frames(tmp_path, monkeypatch):
    import json
    import sys
    from types import SimpleNamespace
    from tools import dinov2_lab, studio_import, studio_local

    def infer(model, params, frames, base, duration, times):
        rows = []
        for i in range(duration // studio_import.STEP_NS):
            index, pts, image, edge = next(frames)
            assert index == i and image.flags.c_contiguous
            assert edge == ("covered" if i else "start")
            rows.append(dict(index=i, block=0, pts=str(pts), boundary=None if i else "start",
                             **(dict(decision="background", scores=[0., 0., 1.])
                                if i >= 4 else dict(decision="warmup"))))
        return [*rows, {"eof": None}]

    script = tmp_path / "visual_adapter.py"
    script.touch()
    script.with_name("head-flowbase_strict.npz").touch()
    monkeypatch.setitem(sys.modules, "visual_adapter", SimpleNamespace(
        __file__=str(script), weights=lambda: None, infer=infer))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(dinov2_lab, "DinoV2Embedding", lambda *a, **k: None)
    pulse = tmp_path / "pulse.json"
    run = studio_import.sampler(tmp_path, script, studio_local.model_identity(script), progress=pulse)
    path = tmp_path / "verified.mp4"
    studio_local.generate(path, 88)
    mapping = dict(first=512, pts=[str(i*studio_import.STEP_NS) for i in range(512, 600)])
    result = run(path, mapping)
    assert result["frames"] == 88 and result["scored"] == 84 and not result["events"]
    assert json.loads(pulse.read_bytes())["processed"] == 600
    mapping["pts"].pop()
    with pytest.raises(ValueError, match="trailing"):
        run(path, mapping)


def test_camera_no_catchup_across_segments(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from tools import dinov2_lab, studio_import, studio_local

    now = 0.
    captures = []

    def advance(seconds):
        nonlocal now
        now += seconds

    def infer(model, params, frames, base, duration, times):
        rows = []
        for i, pts, _, _ in frames:
            assert pts == i * 40_000_000
            captures.append(now)
            advance(.2 if len(captures) == 1 else .005)
            rows.append(dict(index=i, block=0, pts=str(pts), boundary=None if i else "start",
                             decision="warmup"))
        return [*rows, {"eof": None}]

    script = tmp_path / "visual_adapter.py"
    script.touch()
    script.with_name("head-flowbase_strict.npz").touch()
    monkeypatch.setitem(sys.modules, "visual_adapter", SimpleNamespace(
        __file__=str(script), weights=lambda: None, infer=infer))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(studio_import, "monotonic", lambda: now)
    monkeypatch.setattr(studio_import, "sleep", advance)
    monkeypatch.setattr(dinov2_lab, "DinoV2Embedding", lambda *a, **k: None)
    run = studio_import.sampler(tmp_path, script, studio_local.model_identity(script),
                                progress=tmp_path / "pulse.json", camera=True)
    path = tmp_path / "segment.mp4"
    studio_local.generate(path, 4)
    for first in (0, 4):
        run(path, dict(first=first, pts=[str(i*40_000_000) for i in range(first, first+4)]))
    assert captures == pytest.approx([0., .2, .24, .28, .32, .36, .40, .44])
