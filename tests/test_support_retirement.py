import asyncio
import os
import sys
from time import time
from uuid import uuid4

import pytest

from tools import mvp16, studio_jobs
from tools.support_retirement import CandidateHost

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX generated lab")


@pytest.mark.parametrize("case", ["approved", "different_recipe", "permission_lost"])
def test_first_ipc_grant_checks_effective_recipe_and_authority(tmp_path, case):
    async def scenario():
        idle = asyncio.Event()
        idle.set()
        worker = tmp_path / "request"
        recipe = "c"*64
        requested = "d"*64 if case == "different_recipe" else recipe
        worker.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
root = Path(json.loads(sys.stdin.readline())["directory"])
(root / "started").touch()
print(json.dumps(["grant", "source", {requested!r}]), flush=True)
(root / "reply").write_text(json.loads(sys.stdin.readline()))
""")
        worker.chmod(0o700)
        root = tmp_path / "state"

        def available(model, version):
            return (model, version) == ("a"*64, recipe) and not (
                case == "permission_lost" and (root / "started").exists()
            )

        host = CandidateHost(root, tmp_path, (worker, worker), worker, "a"*64, idle,
                             approved_model="a"*64, approved_recipe=recipe, resource_check=available)
        async with host.lifespan():
            nonce = str(uuid4())
            await host.command(dict(op="start", count=600, nonce=nonce), "a", "token", lambda: True)
            await asyncio.wait_for(idle.wait(), 5)
            assert (root / "started").exists()
            jobs = host.db.execute("SELECT id,recipe FROM jobs").fetchall()
            key, = host.db.execute("SELECT job FROM grants WHERE nonce=?", (nonce,)).fetchone()
            if case == "approved":
                assert jobs == [(key, recipe)] and (root / "reply").read_text() == key
                assert studio_jobs.permit_path(root, key).is_file()
            else:
                assert (jobs, key, len(list(root.glob("permit-*"))), (root / "reply").exists()) == (
                    [], None, 0, False
                )
                assert "a" in host.failed

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["start", "resume"])
def test_authority_lost_after_grant_denies_next_ipc_permit_and_drains(tmp_path, operation):
    async def scenario():
        idle = asyncio.Event()
        idle.set()
        worker = tmp_path / "request"
        recipe = "c"*64
        worker.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
args = json.loads(sys.stdin.readline())
root = Path(args["directory"])
if not args["key"]:
    print(json.dumps(["grant", "source", {recipe!r}]), flush=True)
    json.loads(sys.stdin.readline())
print('["permit"]', flush=True)
assert json.loads(sys.stdin.readline()) is True
(root / "withdrawn").touch()
print('["permit"]', flush=True)
if sys.stdin.readline().strip() == "true":
    (root / "late").touch()
""")
        worker.chmod(0o700)
        root = tmp_path / "state"

        def reopen():
            return CandidateHost(root, tmp_path, (worker, worker), worker, "a"*64, idle,
                                 approved_model="a"*64, approved_recipe=recipe,
                                 resource_check=lambda *_: not (root / "withdrawn").exists())

        host = reopen()
        async with host.lifespan():
            request = dict(op="start", count=600, nonce=str(uuid4()))
            if operation == "resume":
                key = mvp16.grant(host.db, "a", "source", recipe, 600, time()+120)
                host.db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), "a", time(), key))
                studio_jobs.permit_path(root, key).touch(mode=0o600)
                request = dict(op="resume", id=key, attempt=None)
            await host.command(request, "a", "token", lambda: True)
            # No list, explicit retirement or subsequent command can trigger the stop.
            await asyncio.wait_for(idle.wait(), 5)
            assert (root / "withdrawn").exists() and not (root / "late").exists()
            assert host.reason == "resources_unavailable"
        assert not list(root.glob("permit-*"))
        with mvp16.journal(root) as db:
            assert not db.execute("SELECT id FROM jobs WHERE NOT withdrawn").fetchall()
        restarted = reopen()
        async with restarted.lifespan():
            with pytest.raises(PermissionError):
                await restarted.command({"op": "list"}, "a", "token", lambda: True)

    asyncio.run(scenario())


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


@pytest.mark.parametrize("reason", ["model_retired", "version_replaced", "resources_unavailable"])
def test_explicit_retirement_never_purges_another_candidates_journal(tmp_path, reason):
    async def scenario():
        def reopen(model, recipe):
            return CandidateHost(tmp_path / "state", tmp_path, (None, None), None, model,
                                 asyncio.Event(), approved_model=model, approved_recipe=recipe,
                                 resource_check=lambda *_: True)

        recipe = "c"*64
        original = reopen("a"*64, recipe)
        async with original.lifespan():
            key = mvp16.grant(original.db, "owner", "source", recipe, 600, time()+120)
            marker = studio_jobs.permit_path(original.directory, key)
            marker.touch(mode=0o600)
            original.db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), "owner", time(), key))
            original.db.execute("INSERT INTO reviews VALUES(?,?,?,?)", (key, 0, 0, "uncertain"))
            before = list(original.db.iterdump())

        wrong = reopen("b"*64, "d"*64)
        async with wrong.lifespan():
            with pytest.raises(PermissionError, match="journal"):
                await wrong.retire(reason)
            assert wrong.reason is None and not wrong.affected and not wrong.revoking
            assert marker.is_file() and list(wrong.db.iterdump()) == before

        owner = reopen("a"*64, recipe)
        async with owner.lifespan():
            assert mvp16.check(owner.db, key, "owner") == ("source", recipe, 600)
            await owner.retire(reason)
            assert owner.affected == {key} and not marker.exists()
            assert not owner.db.execute("SELECT * FROM reviews").fetchall()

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


@pytest.mark.parametrize("cancel_count,fail", [(0, True), (1, False), (3, False), (3, True)])
def test_shutdown_owns_journal_until_retirement_finishes(tmp_path, cancel_count, fail):
    import fcntl

    async def scenario():
        host = CandidateHost(tmp_path / "state", tmp_path, (None, None), None, "a"*64,
                             asyncio.Event(), approved_model="a"*64, approved_recipe="c"*64,
                             resource_check=lambda *_: True)
        entered, release = asyncio.Event(), asyncio.Event()
        original = host._retire_all

        async def hold():
            entered.set()
            await release.wait()
            assert host.db.execute("SELECT 1").fetchone()[0] == 1
            if fail:
                raise RuntimeError("generated withdrawal failure")
            await original()

        host._retire_all = hold

        async def owner():
            async with host.lifespan():
                host._begin_retirement("version_replaced")

        closing = asyncio.create_task(owner())
        try:
            await asyncio.wait_for(entered.wait(), 5)
            for _ in range(cancel_count):
                closing.cancel()
                await asyncio.sleep(0)
                assert not closing.done() and not host._drain.done()
                assert host.db is not None
                with pytest.raises(BlockingIOError):
                    with studio_jobs.lease(host.directory, fcntl):
                        raise AssertionError("lease released early")
        finally:
            release.set()
        if cancel_count:
            with pytest.raises(asyncio.CancelledError) as caught:
                await closing
            if fail:
                assert isinstance(caught.value.__cause__, RuntimeError)
                assert str(caught.value.__cause__) == "generated withdrawal failure"
        else:
            with pytest.raises(RuntimeError, match="generated withdrawal failure"):
                await closing
        assert host._drain.done() and host.db is None
        with studio_jobs.lease(host.directory, fcntl):
            pass

    asyncio.run(scenario())


def test_partial_withdrawal_denies_reads_and_retry_finishes(tmp_path):
    async def scenario():
        host = CandidateHost(tmp_path / "state", tmp_path, (None, None), None, "a"*64,
                             asyncio.Event(), approved_model="a"*64, approved_recipe="c"*64,
                             resource_check=lambda *_: True)
        async with host.lifespan():
            keys = []
            for owner in ("a", "b"):
                key = mvp16.grant(host.db, owner, "source", "c"*64, 600, time()+120)
                host.db.execute("INSERT INTO grants VALUES(?,?,?,?)", (str(uuid4()), owner, time(), key))
                studio_jobs.permit_path(host.directory, key).touch(mode=0o600)
                keys.append(key)
            withdraw = host._withdraw
            calls = []

            def fail_second(target):
                calls.append(target)
                if len(calls) >= 2:
                    raise OSError("generated partial withdrawal")
                withdraw(target)

            host._withdraw = fail_second
            try:
                await host.retire("version_replaced")
            except OSError as error:
                assert str(error) == "generated partial withdrawal"
            else:
                raise AssertionError("Partial withdrawal reported success")
            assert host.db.execute("SELECT COUNT(*) FROM jobs WHERE NOT withdrawn").fetchone()[0] == 1
            assert not any(studio_jobs.permit_path(host.directory, k).exists() for k in keys)
            for owner in ("a", "b"):
                try:
                    await host.command({"op": "list"}, owner, "token", lambda: True)
                except PermissionError:
                    pass
                else:
                    raise AssertionError("Read allowed after failed retirement")
            host._withdraw = withdraw
            await host.retire("version_replaced")
            assert not host.db.execute("SELECT id FROM jobs WHERE NOT withdrawn").fetchall()
            assert host.reason == "version_replaced" and host.affected == set(keys)
            assert not host.revoking
            assert not any(studio_jobs.permit_path(host.directory, k).exists() for k in keys)

    asyncio.run(scenario())
