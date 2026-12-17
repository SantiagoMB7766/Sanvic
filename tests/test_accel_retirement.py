from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import sqlite3
from threading import Event

import pytest

from tools.accel_retirement import Fixture, Lease, State


A = Lease("a"*64, "a1", "c"*64, "lab", 50)
B = Lease("b"*64, "b1", "d"*64, "lab", 60)


def available(model, recipe):
    return (model, recipe) in ((A.model, A.recipe), (B.model, B.recipe))


@pytest.fixture
def custody(tmp_path):
    path = tmp_path / "authority.sqlite"
    witness = [State().seal]
    clock = [10]

    def ack(state):
        witness[0] = state.seal
        return state

    def connect():
        return Fixture(sqlite3.connect(path, timeout=1), lambda: witness[0], lambda: clock[0])

    first = connect()
    with closing(first.db):
        active = ack(first.grant(first.provision(), A))
    return connect, ack, clock, active


def test_stale_restore_withdrawal_crash_and_new_version(custody):
    connect, ack, _, active = custody
    gate = connect()
    with closing(gate.db):
        check = gate.guard(active, "lab", available)
        assert check(A.model, A.recipe)
        before, = gate.db.execute("SELECT body FROM authority").fetchone()
        stop = gate.stop(active, terminal=True)
        assert not check(A.model, A.recipe)  # witness has not acknowledged yet
        ack(stop)
    gate = connect()
    with closing(gate.db):
        with pytest.raises(PermissionError):
            gate.grant(stop, B)
        with pytest.raises(PermissionError):
            gate.drained(stop, confirmed=lambda _: False)
        idle = ack(gate.drained(stop, confirmed=lambda s: s.draining == A))
        with pytest.raises(PermissionError):
            gate.grant(idle, replace(A, version="renamed", expires=100))
        eligible = ack(gate.grant(idle, B))
        assert gate.guard(eligible, "lab", available)(B.model, B.recipe)
        with pytest.raises(PermissionError):
            gate.record(active, "lab", "1"*64, "2"*64, resources=available)
        with gate.db:
            gate.db.execute("UPDATE authority SET body=?", (before,))
        assert not gate.guard(active, "lab", available)(A.model, A.recipe)
        assert not gate.db.execute("SELECT * FROM receipts").fetchall()


def test_rollback_requires_new_generation_and_publication_check(custody):
    connect, ack, clock, active = custody
    gate = connect()
    with closing(gate.db):
        old = gate.guard(active, "lab", available)
        for lease in (B, replace(A, expires=80)):
            stop = ack(gate.stop(active, terminal=False))
            idle = ack(gate.drained(stop, confirmed=lambda _: True))
            with pytest.raises(PermissionError):
                gate.grant(State(), lease)
            active = ack(gate.grant(idle, lease))
        assert not old(A.model, A.recipe)
        assert not gate.guard(active, "other", available)(A.model, A.recipe)
        assert not gate.guard(active, "lab", available)(A.model, B.recipe)
        assert not gate.guard(active, "lab", lambda *_: False)(A.model, A.recipe)
        gate.record(active, "lab", "1"*64, "2"*64, resources=available)
        with pytest.raises(sqlite3.IntegrityError):
            gate.record(active, "lab", "1"*64, "3"*64, resources=available)
        clock[0] = 80
        with pytest.raises(PermissionError):
            gate.record(active, "lab", "4"*64, "2"*64, resources=available)
        assert gate.db.execute("SELECT generation FROM receipts").fetchall() == [(7,)]


def test_receipt_uniqueness_does_not_span_same_generation_restore(custody):
    connect, _, _, active = custody
    gate = connect()
    attempt = "1" * 64
    with closing(gate.db), closing(sqlite3.connect(":memory:")) as before:
        gate.db.backup(before)
        gate.record(active, "lab", attempt, "2" * 64, resources=available)
        first = gate.db.execute("SELECT generation, seal FROM receipts").fetchone()
        with pytest.raises(sqlite3.IntegrityError):
            gate.record(active, "lab", attempt, "3" * 64, resources=available)

        before.backup(gate.db)
        assert gate.guard(active, "lab", available)(A.model, A.recipe)
        assert gate.db.execute("SELECT 1 FROM receipts").fetchall() == []
        gate.record(active, "lab", attempt, "3" * 64, resources=available)
        generation, seal = gate.db.execute("SELECT generation, seal FROM receipts").fetchone()
        assert generation == first[0] == active.generation
        assert seal != first[1]


@pytest.mark.parametrize("damage", ["DELETE FROM authority", "DROP TABLE authority",
                                    "UPDATE authority SET body='{'"])
def test_missing_or_damaged_authority_cannot_bootstrap(custody, damage):
    connect, _, _, active = custody
    gate = connect()
    with closing(gate.db):
        with gate.db:
            gate.db.execute(damage)
        assert not gate.guard(active, "lab", available)(A.model, A.recipe)
        with pytest.raises(PermissionError):
            gate.provision()


def test_worker_admitted_before_retirement_cannot_publish_after_it(custody):
    connect, ack, _, active = custody
    admitted, resume = Event(), Event()

    def worker():
        gate = connect()
        with closing(gate.db):
            assert gate.guard(active, "lab", available)(A.model, A.recipe)
            admitted.set()
            assert resume.wait(5)
            gate.record(active, "lab", "1"*64, "2"*64, resources=available)

    gate = connect()
    with closing(gate.db), ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        assert admitted.wait(5)
        ack(gate.stop(active, terminal=True))
        resume.set()
        with pytest.raises(PermissionError):
            future.result(timeout=5)
        assert gate.db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not gate.db.execute("SELECT * FROM receipts").fetchall()
