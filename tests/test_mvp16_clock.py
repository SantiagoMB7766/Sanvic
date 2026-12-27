"""Generated transport and ledger checks, without weights or private media."""

from hashlib import sha256
import json
import os
from time import time

import pytest

from tools import mvp16 as lab
from tools.mvp16_media import isolated


@pytest.mark.parametrize("count", [600, 1500])
def test_original_identity_bytes(count):
    for revision in (0, 7):
        fields = ['a]"ñ', "video", "recipe", revision]
        agenda = [[i // 256, i, str(i * 40_000_000)] for i in range(count)]
        raw = json.dumps(["generated-square-v2", *fields, agenda], separators=(",", ":"))
        assert lab.identity(*fields[:3], count, revision) == sha256(raw.encode()).hexdigest()


@pytest.mark.parametrize("error", ["origin", "boolean", "float", "gap", "short", "zero", "shift"])
def test_invalid_checkpoint_clock(error):
    mapping = dict(original="v", first=512, pts=[str(i * 40_000_000) for i in range(512, 600)])
    clocks = [[24 * i, 1, 600] for i in range(88)]
    part = dict(map=mapping, clocks=clocks)
    lab._check_clock(part, 512, 600, "v")
    if error == "origin":
        mapping["first"] = 512.0
    elif error == "boolean":
        clocks[0][0] = False
    elif error == "float":
        clocks[0][1] = 1.0
    elif error == "gap":
        clocks[2] = clocks[1]
    elif error == "short":
        clocks.pop()
    elif error == "zero":
        clocks[0][2] = 0
    else:
        mapping["pts"][-1] = str(600 * 40_000_000)
    with pytest.raises(ValueError):
        lab._check_clock(part, 512, 600, "v")


@pytest.mark.skipif(os.name != "posix", reason="POSIX generated lab")
def test_worker_clock_rejection_and_resume(tmp_path):
    pytest.importorskip("av")
    tmp_path.chmod(0o700)
    with isolated(600) as (_, stream):
        video = next(stream)[0]["original"]

    class Worker:
        recipe = "clock-control"
        mode = "empty"

        def segment(self, mapping, frames, authorize):
            clocks = [list(c) for c, _ in frames]
            if mapping["first"] == 512:
                if self.mode == "empty":
                    clocks.clear()
                elif self.mode == "rescale":
                    clocks[1][0] *= 2
                    clocks[1][2] *= 2
            return dict(map=mapping, clocks=clocks, events=[], lost=0)

    worker = Worker()
    with lab.journal(tmp_path) as db:
        key = lab.grant(db, "a", video, worker.recipe, 600, time()+120)
        progress = []

        def run(revision):
            lab.run(db, key, "a", worker, resume_revision=revision,
                    progress=lambda *args: progress.append(args[-1]))

        with pytest.raises(ValueError, match="agenda"):
            run(None)
        assert lab.snapshot(db, key, "a")["processed"] == 512
        worker.mode = "rescale"
        with pytest.raises(ValueError, match="differs from decoder"):
            run(0)
        assert progress == [256, 512]
        worker.mode = "valid"
        run(0)
        assert progress == [256, 512, 600]
        assert lab.snapshot(db, key, "a")["processed"] == 600
        # A self-consistent historical digest alone is insufficient.
        part = lab.read(db, key, "a", 512)
        part["clocks"][0][0] = False
        db.execute("UPDATE parts SET data=?,digest=? WHERE job=? AND pos=512",
                   (lab.canonical(part), lab.fingerprint([key, 512, part]), key))
        with pytest.raises(ValueError, match="clock"):
            lab.snapshot(db, key, "a")
