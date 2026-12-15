"""Transport faults only. No synthetic neural decisions or private fixtures."""

import asyncio
from dataclasses import replace
from hashlib import sha256
import os
from threading import Event
from time import monotonic, time
from uuid import uuid4

import pytest

from tools import generated_stream as stream, mvp16, studio_jobs, studio_progress as live
from tools.mvp16_media import valid_receipt
from tools.studio_import import ClockScope, clock_guard


def feed(monkeypatch, transform):
    samples = stream.samples
    clock = iter(range(0, 1000*stream.STEP_NS, stream.STEP_NS))

    def run(count, stop, *, first):
        yield from transform(samples(count, stop, first=first, clock=lambda: next(clock)))

    monkeypatch.setattr(stream, "samples", run)
    monkeypatch.setattr(live, "monotonic_ns", lambda: 1000*stream.STEP_NS)


def test_resume_global_pts_and_exact_reconstruction(monkeypatch):
    feed(monkeypatch, iter)
    previews = []
    with live.Table(previews.append).open(600) as (_, segments):
        plan, final = list(segments)[-1]
        clocks = [list(clock) for clock, _ in final]
        receipt = final.finish()
    assert plan["first"] == 512 and plan["pts"][-1] == str(599*stream.STEP_NS)
    assert previews[-1]["index"] == 599 and previews[-1]["inputFps"] == 25
    assert not valid_receipt(receipt, plan)
    part = dict(map=plan, clocks=clocks, transport=receipt)
    assert live.verified(part, 512)
    assert not live.verified(part, 256)
    with live.Table().open(600) as (_, segments):
        _, replay = list(segments)[-1]
        assert [list(c) for c, _ in replay] == clocks
        assert replay.finish() == receipt
    clocks[-1][0] -= 1
    assert not live.verified(part, 512)


@pytest.mark.parametrize("change", [
    dict(index=511), dict(pts_ns=0), dict(segment=1), dict(start=False), dict(captured_ns=-1),
])
def test_bad_delivery_never_commits(monkeypatch, change):
    def corrupt(it):
        first = next(it)
        if "captured_ns" in change:
            yield first
            first = next(it)
        yield replace(first, **change)

    feed(monkeypatch, corrupt)
    with live.Table(lambda _: None).open(600) as (_, segments):
        _, segment = list(segments)[-1]
        with pytest.raises(ValueError, match="discontinuity"):
            list(segment)
        assert segment.receipt is None


@pytest.mark.parametrize("mode", ["short", "extra", "abandon"])
def test_table_eof_fails_closed(monkeypatch, mode):
    def alter(it):
        for sample in it:
            if mode != "short" or sample.index < 599:
                yield sample
        if mode == "extra":
            yield sample

    feed(monkeypatch, alter)
    with live.Table(lambda _: None).open(600) as (_, segments):
        _, segment = list(segments)[-1]
        with pytest.raises(ValueError):
            if mode != "abandon":
                list(segment)
            segment.finish()
        assert segment.receipt is None


def test_stop_during_backpressure():
    stop = Event()
    cursor = stream.samples(600, stop, first=256)
    assert next(cursor).index == 256
    stop.set()
    assert next(cursor, None) is None


@pytest.mark.skipif(os.name != "posix", reason="POSIX lab")
def test_no_alternate_source_or_extra_cycle(tmp_path):
    async def run():
        idle = asyncio.Event()
        idle.set()
        jobs = studio_jobs.Jobs(tmp_path/"slot", tmp_path, None, None, "", idle, progressive=True)
        async with jobs.lifespan():
            for fields in ({"count": 1500}, {"path": "camera"}, {"url": "rtsp://invalid"}):
                command = dict(op="start", nonce=str(uuid4()), count=600)
                with pytest.raises(ValueError):
                    await jobs.command(command | fields, "reviewer", "token", lambda: True)
            assert jobs.db.execute("SELECT COUNT(*) FROM grants").fetchone() == (0,)
            assert jobs.active is None and idle.is_set()
            key = mvp16.grant(jobs.db, "reviewer", live.IDENTITY, "recipe", 600, time()+60)
            jobs.db.execute("INSERT INTO grants VALUES(?,?,?,?)", ("nonce", "reviewer", time(), key))
            marker = studio_jobs.permit_path(jobs.directory, key)
            marker.touch()
            assert jobs._view("reviewer", "token")["jobs"][0]["id"] == key
            marker.unlink()
            with pytest.raises(PermissionError):
                jobs._view("reviewer", "token")
            with pytest.raises(PermissionError):
                await jobs.command(dict(op="resume", id=key, attempt=None), "reviewer", "token", lambda: True)

    asyncio.run(run())


def test_clock_scope_is_local_exact_revocable_and_terminal():
    payload = b"clock test only"
    scope = ClockScope("owner", "job", "attempt", sha256(payload).hexdigest(),
                       len(payload), time()+30, monotonic()+30)
    for changed in (None, replace(scope, principal="other"), replace(scope, attempt="new"),
                    replace(scope, job="other"), replace(scope, deadline=monotonic()-1)):
        current = scope
        check = clock_guard(scope, payload, current=lambda: current)
        assert check(scope.digest)
        current = changed
        assert not check(scope.digest)
        current = scope
        assert not check(scope.digest)
    with pytest.raises(PermissionError):
        clock_guard(scope, payload[::-1], current=lambda: scope)
    with pytest.raises(ValueError):
        clock_guard(scope, bytearray(payload), current=lambda: scope)
    for other in (replace(scope, deadline=monotonic()-1), replace(scope, expires=time()-1),
                  replace(scope, deadline=monotonic()+3600)):
        with pytest.raises(PermissionError):
            clock_guard(other, payload, current=lambda: other)
    replies = iter([scope, None])
    with pytest.raises(PermissionError):
        clock_guard(scope, payload, current=lambda: next(replies))
