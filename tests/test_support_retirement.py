import asyncio
import os
from time import time
from uuid import uuid4

import pytest

from tools import mvp16, studio_jobs
from tools.support_retirement import CandidateHost

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX generated lab")


@pytest.mark.parametrize("reason", ["model_retired", "version_replaced", "resources_unavailable"])
def test_retire_running_candidate_across_owners(tmp_path, reason):
    async def scenario():
        idle = asyncio.Event()
        idle.set()
        worker = tmp_path / "blocked"
        worker.write_text("#!/bin/sh\nexec /bin/sleep 30\n")
        worker.chmod(0o700)
        available = True
        host = CandidateHost(tmp_path / "state", tmp_path, (worker, worker), worker, "a"*64, idle,
                             approved_model="a"*64, resource_check=lambda: available)
        async with host.lifespan():
            def call(op, **fields):
                return host.command(dict(op=op, **fields), "a", "token", lambda: True)

            keys = []
            for owner in ("a", "b"):
                key = mvp16.grant(host.db, owner, "source", "recipe", 600, time()+120)
                host.db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), owner, time(), key))
                studio_jobs.permit_path(host.directory, key).touch(mode=0o600)
                keys.append(key)
            await call("resume", id=keys[0], attempt=None)
            task = host.active.task
            await asyncio.sleep(0)
            if reason == "resources_unavailable":
                available = False
                with pytest.raises(PermissionError):
                    await call("start", count=600, nonce=str(uuid4()))
            else:
                await asyncio.wait_for(host.retire(reason), timeout=5)
            assert task.done() and idle.is_set() and host.reason == reason
            assert host.affected == set(keys)
            assert not list(host.directory.glob("permit-*"))
            assert not host.db.execute("SELECT id FROM jobs WHERE NOT withdrawn").fetchall()
            available = True
            for op in ("resume", "start", "list", "play"):
                with pytest.raises(PermissionError):
                    await call(op)

    asyncio.run(scenario())
