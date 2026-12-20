from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import hashlib
import shutil
import sqlite3
import threading

import pytest

from sanvic import detection, nanodet
from sanvic.detector_lifecycle import Authority, Candidate


Y = Candidate(detection.MODEL_ID)
N = Candidate(nanodet.MODEL_ID)


class Fake:
    def __init__(self, path, settings):
        pass

    def detect(self, frame):
        return (detection.Detection(39, "bottle", 0.9, (1, 2, 3, 4)),)

    def metadata(self):
        return {}


@pytest.fixture
def domain(tmp_path, monkeypatch):
    tick = [1]
    a = Authority(tmp_path / "host.db", tmp_path / "custody.db", now=lambda: tick[0])
    initial = a.provision()
    grant = a.grant(initial, Y, expires_ns=100)
    monkeypatch.setattr(detection, "YoloXDetector", Fake)
    monkeypatch.setattr(nanodet, "NanoDetDetector", Fake)
    monkeypatch.setattr("sanvic.detector_lifecycle._recheck_model", lambda *args: None)
    return a, grant, tick


def read(a, query):
    with closing(sqlite3.connect(a.journal, isolation_level=None)) as db:
        return db.execute(query).fetchall()


def test_withdraw_in_forward_and_reopen(domain, monkeypatch):
    a, grant, tick = domain
    ready = threading.Event()
    release = threading.Event()

    def blocked(self, frame):
        ready.set()
        assert release.wait(5)
        return ()

    monkeypatch.setattr(Fake, "detect", blocked)
    other = Authority(a.journal, a.witness, now=lambda: tick[0])
    with a.load(grant, Y, None) as host, ThreadPoolExecutor(1) as pool:
        pending = pool.submit(host.detect, None)
        try:
            assert ready.wait(5)
            barrier = other.stop(grant, "retired")
            with pytest.raises(sqlite3.OperationalError):
                other.drained(barrier)
            with pytest.raises(PermissionError):
                other.grant(barrier, N, expires_ns=80)
            with pytest.raises(PermissionError):
                other.stop(grant, "degraded")
        finally:
            release.set()
        with pytest.raises(PermissionError):
            pending.result(5)
    with pytest.raises(PermissionError):
        host.detect(None)
    assert not read(a, "SELECT * FROM receipts")
    idle = other.drained(other.inspect())
    with pytest.raises(PermissionError):
        other.grant(idle, replace(Y, max_forward_ns=4), expires_ns=80)
    new = other.grant(idle, N, expires_ns=80)
    with other.load(new, N, None) as active:
        assert active.detect(None) == ()


def test_restore_same_generation_before_receipt_and_tamper(domain, tmp_path):
    a, grant, _ = domain
    backup = tmp_path / "backup"
    shutil.copyfile(a.journal, backup)
    with a.load(grant, Y, None) as host:
        host.infer(None, "0" * 64)
        with pytest.raises(sqlite3.IntegrityError):
            host.infer(None, "0" * 64)
    good = tmp_path / "good"
    shutil.copyfile(a.journal, good)
    shutil.copyfile(backup, a.journal)
    with pytest.raises(PermissionError):
        a.inspect()
    shutil.copyfile(good, a.journal)
    assert a.inspect() == grant
    with a.load(grant, Y, None) as host:
        read(a, "DELETE FROM receipts")
        with pytest.raises(PermissionError):
            host.detect(None)
    with pytest.raises(PermissionError):
        a.inspect()


def test_aborted_witness_write_rolls_back_both_databases(domain):
    a, grant, _ = domain
    with closing(sqlite3.connect(a.witness, isolation_level=None)) as db:
        db.execute("CREATE TRIGGER broken BEFORE UPDATE ON anchor "
                   "BEGIN SELECT RAISE(ABORT,'no space'); END")
        with pytest.raises(sqlite3.IntegrityError):
            a.stop(grant, "retired")
        db.execute("DROP TRIGGER broken")
    assert a.inspect() == grant
    assert a.stop(grant, "retired").phase == "draining"


def test_failed_publication_never_returns_output(domain):
    a, grant, _ = domain
    with a.load(grant, Y, None) as host:
        read(a, "CREATE TRIGGER full BEFORE INSERT ON receipts "
                "BEGIN SELECT RAISE(ABORT,'full'); END")
        with pytest.raises(sqlite3.IntegrityError):
            host.detect(None)
        assert not read(a, "SELECT * FROM receipts")
        assert a.inspect() == grant


@pytest.mark.parametrize("tick_after", [0, 100, True])
def test_clock_checked_after_forward_and_stop_still_available(domain, tick_after):
    a, grant, tick = domain

    def after():
        tick[0] = tick_after
        return True

    with a.load(grant, Y, None, resources=after) as host:
        with pytest.raises(PermissionError):
            host.detect(None)
        assert not read(a, "SELECT * FROM receipts")
    assert a.stop(grant, "retired").phase == "draining"


def test_no_automatic_recovery_or_reuse_of_old_grant(domain):
    a, grant, _ = domain
    with a.load(grant, Y, None, resources=lambda: 1) as host:
        with pytest.raises(PermissionError):
            host.detect(None)
    barrier = a.inspect()
    assert barrier.reason == "degraded"
    rollback = a.grant(a.drained(barrier), Y, expires_ns=100)
    for token, profile in [(grant, Y), (rollback, N), (rollback, replace(Y, max_forward_ns=1))]:
        with pytest.raises(PermissionError), a.load(token, profile, None):
            pytest.fail("stale worker started")
    with a.load(rollback, Y, None) as active:
        assert active.metadata()["generation"] == 4
        assert active.detect(None)[0].class_id == 39


def test_budget_overrun_is_durable(domain, monkeypatch):
    a, grant, _ = domain
    candidate = replace(Y, max_forward_ns=100)
    new = a.grant(a.drained(a.stop(grant, "replaced")), candidate, expires_ns=80)
    with a.load(new, candidate, None) as host:
        ticks = iter([100, 200, 201, 302])
        monkeypatch.setattr("sanvic.detector_lifecycle.time.monotonic_ns", lambda: next(ticks))
        assert host.detect(None)
        with pytest.raises(TimeoutError):
            host.detect(None)
    assert a.inspect().reason == "degraded"
    assert len(read(a, "SELECT * FROM receipts")) == 1


def test_concurrent_attempt_has_a_single_receipt(domain):
    a, grant, _ = domain
    with a.load(grant, Y, None) as host, ThreadPoolExecutor(4) as pool:
        attempts = [pool.submit(host.infer, None, "a" * 64) for _ in range(4)]
        results = [f.exception() for f in attempts]
        assert results.count(None) == 1
        assert sum(isinstance(e, sqlite3.IntegrityError) for e in results) == 3
    assert len(read(a, "SELECT * FROM receipts")) == 1
    assert a.inspect() == grant


def test_witness_missing_never_recreated(domain):
    a, grant, _ = domain
    a.witness.unlink()
    with pytest.raises(FileNotFoundError):
        a.inspect()
    with pytest.raises(FileExistsError):
        a.provision()
    assert not a.witness.exists()


def test_wal_rejected(domain):
    a, grant, _ = domain
    read(a, "PRAGMA journal_mode=WAL")
    with pytest.raises(PermissionError):
        a.inspect()


def _bundle(a, grant):
    with a.load(grant, Y, None) as host:
        for token in ("0" * 64, "1" * 64):
            host.infer(None, token)
    receipts = read(a, "SELECT attempt,result FROM receipts ORDER BY rowid")
    return dict(attempt="b" * 64, payload=b"complete", inputs=tuple(receipts))


def test_load_failure_disables_before_retry(domain, monkeypatch):
    a, grant, _ = domain

    def fail(*args):
        raise ValueError("bad model")

    with monkeypatch.context() as m:
        m.setattr(detection, "YoloXDetector", fail)
        with pytest.raises(ValueError, match="bad model"), a.load(grant, Y, None):
            pytest.fail()
    assert a.inspect().reason == "degraded"
    with pytest.raises(PermissionError), a.load(grant, Y, None):
        pytest.fail()


def test_bundle_rollback_on_clock_or_witness_failure(domain):
    a, grant, tick = domain
    bundle = _bundle(a, grant)
    decisions = iter((1, 100))

    def clock():
        tick[0] = next(decisions)
        return True

    with pytest.raises(PermissionError):
        a.publish(grant, Y, **bundle, permitted=clock)
    tick[0] = 2
    with closing(sqlite3.connect(a.witness, isolation_level=None)) as db:
        db.execute("CREATE TRIGGER broken BEFORE UPDATE ON anchor "
                   "BEGIN SELECT RAISE(ABORT,'no space'); END")
        with pytest.raises(sqlite3.IntegrityError):
            a.publish(grant, Y, **bundle, permitted=lambda: True)
        db.execute("DROP TRIGGER broken")
    assert not read(a, "SELECT name FROM sqlite_master WHERE name='local_delivery'")
    assert len(read(a, "SELECT * FROM receipts")) == 2
    assert a.inspect() == grant


def test_bound_receipts_and_prior_bytes_must_match(domain):
    a, grant, _ = domain
    bundle = _bundle(a, grant)
    first, second = bundle["inputs"]
    for bad in ((second, first), (first, first), (("2" * 64, first[1]),), ((first[0], "bad"),)):
        with pytest.raises(PermissionError):
            a.publish(grant, Y, **dict(bundle, inputs=bad), permitted=lambda: True)
    assert a.publish(grant, Y, **bundle, permitted=lambda: True)
    with pytest.raises(ValueError, match="Conflicting"):
        a.publish(grant, Y, **dict(bundle, payload=b"edited"), permitted=lambda: True)
    assert read(a, "SELECT payload FROM local_delivery") == [(b"complete",)]
    read(a, "DELETE FROM local_delivery")
    with pytest.raises(PermissionError, match="Missing"):
        a.inspect()
    with pytest.raises(PermissionError):
        a.publish(grant, Y, **bundle, permitted=lambda: True)


def test_last_slot_can_acknowledge_retry_but_never_insert(domain, monkeypatch):
    a, grant, _ = domain
    bundle = _bundle(a, grant)
    monkeypatch.setattr("sanvic.detector_lifecycle._LIMIT", 3)
    assert a.publish(grant, Y, **bundle, permitted=lambda: True)
    assert not a.publish(grant, Y, **bundle, permitted=lambda: True)
    with pytest.raises(PermissionError):
        a.publish(grant, Y, **dict(bundle, attempt="9" * 64), permitted=lambda: True)
    assert a.inspect() == grant
    assert len(read(a, "SELECT payload FROM local_delivery")) == 1


def test_stop_serializes_with_publication_in_both_orders(domain):
    a, grant, tick = domain
    bundle = _bundle(a, grant)
    other = Authority(a.journal, a.witness, now=lambda: tick[0])
    start = threading.Event()
    observed = threading.Event()

    def stop():
        assert start.wait(5)
        observed.set()
        return other.stop(grant, "retired")

    def permit():
        start.set()
        assert observed.wait(5)
        return True

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(stop)
        assert a.publish(grant, Y, **bundle, permitted=permit)
        assert future.result(5).phase == "draining"
    with pytest.raises(PermissionError):
        a.publish(grant, Y, **dict(bundle, attempt="c" * 64), permitted=lambda: True)
    assert read(a, "SELECT payload FROM local_delivery") == [(b"complete",)]
    assert len(read(a, "SELECT * FROM receipts")) == 3


@pytest.mark.parametrize("change", ["truncate", "append", "swap", "remove"])
def test_model_change_during_forward_degrades_before_receipt(tmp_path, monkeypatch, change):
    a = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    model = tmp_path / "generated"
    original = bytes(range(256)) * 2048 + b"\x00"
    model.write_bytes(original)
    monkeypatch.setattr(detection, "MODEL_SIZE_BYTES", len(original))
    monkeypatch.setattr(detection, "MODEL_SHA256", hashlib.sha256(original).hexdigest())
    monkeypatch.setattr(detection, "YoloXDetector", Fake)
    grant = a.grant(a.provision(), Y, expires_ns=100)

    def altered(self, frame):
        if change == "remove":
            model.unlink()
        elif change == "truncate":
            model.write_bytes(original[:-1])
        elif change == "append":
            model.write_bytes(original + b"\x00")
        else:
            model.write_bytes(original[:-1] + b"\xff")
        return ()

    with a.load(grant, Y, model) as host:
        host.infer(None, "0" * 64)
        monkeypatch.setattr(Fake, "detect", altered)
        with pytest.raises(ValueError):
            host.infer(None, "1" * 64)
    assert a.inspect().reason == "degraded"
    assert read(a, "SELECT attempt FROM receipts") == [("0" * 64,)]


def test_corrupt_delivery_tail_blocks_later_forwards(domain):
    a, grant, _ = domain
    bundle = _bundle(a, grant)
    data = bytes(range(256)) * 4096
    for i, payload in enumerate((data, data + b"x")):
        a.publish(grant, Y, **dict(bundle, attempt=f"{i:064x}", payload=payload), permitted=lambda: True)
    assert a.inspect() == grant
    with a.load(grant, Y, None) as host:
        with closing(sqlite3.connect(a.journal, isolation_level=None)) as db:
            db.execute("UPDATE local_delivery SET payload=? WHERE rowid=2", (data + b"y",))
        with pytest.raises(PermissionError, match="mismatch"):
            host.infer(None, "a" * 64)
    assert len(read(a, "SELECT * FROM receipts")) == 4
    read(a, "UPDATE local_delivery SET payload='x' WHERE rowid=2")
    with pytest.raises(PermissionError, match="Invalid local delivery"):
        a.inspect()
