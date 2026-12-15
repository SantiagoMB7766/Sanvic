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
                             approved_model="a"*64, approved_recipe="c"*64,
                             resource_check=lambda model, recipe: available)
        async with host.lifespan():
            def call(op, **fields):
                return host.command(dict(op=op, **fields), "a", "token", lambda: True)

            keys = []
            for owner in ("a", "b"):
                key = mvp16.grant(host.db, owner, "source", "c"*64, 600, time()+120)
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


def test_reopen_requires_same_recipe_and_current_authority_even_for_list(tmp_path):
    async def scenario():
        model, recipe = "a"*64, "c"*64
        allowed = {(model, recipe), ("b"*64, "d"*64)}

        def reopen(candidate=model, expected=recipe):
            return CandidateHost(tmp_path / "state", tmp_path, (None, None), None, candidate,
                                 asyncio.Event(), approved_model=candidate, approved_recipe=expected,
                                 resource_check=lambda m, r: (m, r) in allowed)

        async def jobs(host):
            return (await host.command({"op": "list"}, "owner", "token", lambda: True))["jobs"]

        first = reopen()
        async with first.lifespan():
            key = mvp16.grant(first.db, "owner", "source", recipe, 600, time()+120)
            first.db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), "owner", time(), key))
            studio_jobs.permit_path(first.directory, key).touch(mode=0o600)
        other = reopen("b"*64, "d"*64)
        async with other.lifespan():
            with pytest.raises(PermissionError, match="journal"):
                await jobs(other)
        same = reopen()
        async with same.lifespan():
            assert [j["id"] for j in await jobs(same)] == [key]
        allowed.clear()
        revoked = reopen()
        async with revoked.lifespan():
            with pytest.raises(PermissionError, match="resources"):
                await jobs(revoked)
            assert revoked.affected == {key}
            assert not studio_jobs.permit_path(revoked.directory, key).exists()
            allowed.add((model, recipe))
            with pytest.raises(PermissionError):
                await jobs(revoked)

    asyncio.run(scenario())
