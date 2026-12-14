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
