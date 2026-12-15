from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time

import pytest

from tools import mvp16 as lab
from tools.mvp16_blind import discrepancies, sheet
from tools.mvp16_media import decode, isolated

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX lab")


def test_blind_pairing():
    args = ("Y16-001", "0"*64, [str(i) for i in range(14)], "A", int(time())+60)
    with pytest.raises(PermissionError):
        sheet(*args)
    html = sheet(*args, authorized=True)
    assert "__CONFIG__" not in html and "localStorage" not in html
    with pytest.raises(ValueError):
        discrepancies({"reviewer": "A"}, {"reviewer": "A"})


def test_grant_is_not_renewed(tmp_path, monkeypatch):
    with lab.journal(tmp_path) as db:
        key = lab.grant(db, "a", "source", "recipe", 600, time()+10)
        with pytest.raises(PermissionError):
            lab.history(db, key, "b")
        then = time()+11
        monkeypatch.setattr(lab, "time", lambda: then)
        with pytest.raises(PermissionError):
            lab.grant(db, "a", "source", "recipe", 600, then+60)
        lab.cleanup(db)
        assert db.execute("SELECT withdrawn FROM jobs").fetchone() == (1,)


@pytest.mark.parametrize("count", (600, 1500))
def test_transport(count):
    pytest.importorskip("av")
    from tools.studio_local import prepared

    def signatures(stream):
        return [(clock, sha256(image).digest()) for clock, image in stream]

    with TemporaryDirectory() as work, isolated(count) as (proc, stream):
        for (path, ref), (mapping, frames) in zip(prepared(Path(work), count), stream, strict=True):
            assert ref == mapping
            assert signatures(decode(path, ref)) == signatures(frames)
    assert proc.returncode == 0
    with isolated(count) as (proc, stream):
        next(next(stream)[1])
    assert proc.returncode is not None


def test_crash_replay_and_withdrawal(tmp_path):
    pytest.importorskip("av")
    with isolated(600) as (_, stream):
        video = next(stream)[0]["original"]
    with lab.journal(tmp_path) as db:
        key = lab.grant(db, "a", video, "fake", 600, time()+120)
    code = """
import os, sys
from pathlib import Path
from tools.mvp16 import journal, run
class Crash:
    recipe = 'fake'
    def segment(self, mapping, frames, authorize):
        if mapping['first']:
            os._exit(17)
        return {'map': mapping, 'events':[sum(1 for _ in frames)]}
with journal(Path(sys.argv[1])) as db:
    run(db,sys.argv[2],'a',Crash())
"""
    result = subprocess.run([sys.executable, "-c", code, str(tmp_path), key], timeout=30)
    assert result.returncode == 17

    class Resume:
        recipe = "fake"

        def segment(self, mapping, frames, authorize):
            assert mapping["first"] != 0
            return {"map": mapping, "events": [sum(1 for _ in frames)]}

    with lab.journal(tmp_path) as db:
        with pytest.raises(PermissionError):
            lab.run(db, key, "a", Resume())
        with pytest.raises(PermissionError):
            lab.run(db, key, "a", Resume(), resume_revision=1)
        lab.run(db, key, "a", Resume(), resume_revision=0)
        assert [p["events"][0] for p in lab.history(db, key, "a")[0]] == [256, 256, 88]
        lab.review(db, key, "a", 0, 0, "uncertain")
    with lab.journal(tmp_path) as db:
        assert lab.history(db, key, "a")[1] == [(0, 0, "uncertain")]
        db.execute("UPDATE parts SET data='{}' WHERE pos=0")
        with pytest.raises(ValueError, match="Corrupt"):
            lab.read(db, key, "a", 0)
        lab.cleanup(db, (key, "a"))
        with pytest.raises(PermissionError):
            lab.run(db, key, "a", Resume())
        assert not db.execute("SELECT * FROM parts").fetchall()
        assert not db.execute("SELECT * FROM reviews").fetchall()


def test_withdraw_during_analysis(tmp_path, monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def fake_stream(count):
        yield None, [({"first": 0, "original": "drawing"}, [])]

    class Interrupt:
        recipe = "fake"

        def segment(self, mapping, frames, authorize):
            authorize()
            with lab.journal(tmp_path) as other:
                lab.cleanup(other, (key, "a"))
            return {"map": mapping}

    monkeypatch.setattr(lab, "isolated", fake_stream)
    with lab.journal(tmp_path) as db:
        key = lab.grant(db, "a", "drawing", "fake", 600, time()+60)
        with pytest.raises(PermissionError):
            lab.run(db, key, "a", Interrupt())
        assert not db.execute("SELECT * FROM parts").fetchall()


def test_stale_attempt_and_geometry(tmp_path):
    from tools.mvp16_worker import validate_track

    validate_track([140, 0, 500, 640])
    for bad in ([139, 0, 500, 640], [140, 10, 141, 9], [True, 1, 200, 300]):
        with pytest.raises(ValueError):
            validate_track(bad)
    with lab.journal(tmp_path) as db:
        key = lab.grant(db, "a", "source", "recipe", 600, time()+60)
        db.execute("UPDATE jobs SET attempt='current'")
        with pytest.raises(PermissionError):
            lab.check(db, key, "a", "old")
        lab.cleanup(db, (key, "a"))
        other = lab.grant(db, "a", "source", "recipe", 600, time()+60, revision=1)
        assert key != other
        with pytest.raises(PermissionError):
            lab.check(db, key, "a", "current")
