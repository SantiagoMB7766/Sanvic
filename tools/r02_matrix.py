"""Reproduce the offline CPU detector handoff on a host with both pinned exports."""

import argparse
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
import hashlib
import json
import multiprocessing
from pathlib import Path
import platform
import shutil
import sqlite3
import tempfile
import time
from typing import Iterator

import cv2
import numpy as np

from sanvic import detection, nanodet
from sanvic.detector_lifecycle import Authority, Candidate, State
from sanvic.object_dataset import new_output
from sanvic.synthetic import stop_sign_frame
from tools.physical_host_preflight import checkout_revision, process_memory


def _require(condition: bool, stage: str) -> None:
    if not condition:
        raise RuntimeError(f"Incomplete detector matrix: {stage}")


@contextmanager
def _reject(error: type[Exception], stage: str) -> Iterator[None]:
    try:
        yield
    except error:
        return
    raise RuntimeError(f"Unexpected acceptance: {stage}")


def _cpu() -> None:
    cv2.setNumThreads(0)  # Disable parallel regions, including on GCD.
    cv2.ocl.setUseOpenCL(False)


def _pending(pipe, journal: Path, witness: Path, grant: State, model: Path) -> None:
    """Run a real forward, then hold the result before the publication transaction."""
    _cpu()
    owner = Authority(journal, witness)
    resumed = False

    def available() -> bool:
        nonlocal resumed
        pipe.send(("forward_complete", process_memory()))
        resumed = pipe.poll(30) and pipe.recv() == "continue"
        return resumed

    with owner.load(grant, Candidate(detection.MODEL_ID), model, resources=available) as host:
        with _reject(PermissionError, "late publication"):
            host.infer(stop_sign_frame(), f"f{grant.generation:063x}")
        # A denial caused by failed IPC is not evidence that the stop worked.
        _require(resumed, "barrier acknowledgement")
        with _reject(PermissionError, "next admission"):
            host.detect(stop_sign_frame())
    pipe.send("denied_and_closed")
    pipe.close()


def _stop_in_flight(owner: Authority, grant: State, model: Path, reason: str) -> tuple[State, dict]:
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=_pending, args=(child, owner.journal, owner.witness, grant, model))
    with parent, child:
        proc.start()
        try:
            child.close()
            _require(parent.poll(60), "forward timeout")
            status, memory = parent.recv()
            _require(status == "forward_complete", "real forward")
            barrier = owner.stop(grant, reason)
            with _reject(sqlite3.OperationalError, "early drain"):
                owner.drained(barrier)
            parent.send("continue")
            _require(parent.poll(30) and parent.recv() == "denied_and_closed", "withdrawal")
            proc.join(30)
            _require(proc.exitcode == 0, "worker exit")
        finally:
            if proc.is_alive():
                proc.kill()
                proc.join(10)
            proc.close()
    return barrier, memory


def _check_receipts(file: Path, expected: list[tuple[str, int, str]]) -> None:
    # Independent of the ledger reader: rebuild result digests from the caller's
    # actual return values and compare every row, including order and omissions.
    with closing(sqlite3.connect(file)) as db:
        _require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "integrity")
        rows = db.execute("SELECT attempt,generation,result FROM receipts ORDER BY rowid").fetchall()
        _require(rows == expected, "receipt sequence")


def exercise(yolox: Path, nano: Path) -> dict:
    """Use a private throwaway custody domain; never touch a deployed grant."""
    _cpu()
    start = time.monotonic_ns()
    first = Candidate(detection.MODEL_ID)
    update = Candidate(nanodet.MODEL_ID)
    slow = replace(first, max_forward_ns=1)
    picture = stop_sign_frame()
    black = np.zeros_like(picture)
    expected = []
    samples = []
    changes = []
    workers = []

    def keep(state: State) -> State:
        changes.append((state.generation, state.phase, state.reason))
        return state

    def interrupt(grant: State, reason: str) -> State:
        barrier, memory = _stop_in_flight(owner, grant, yolox, reason)
        _require(owner.inspect() == barrier, "durable barrier")
        _check_receipts(journal, expected)
        workers.append(dict(generation=grant.generation, reason=reason, memory=memory))
        return keep(barrier)

    def observe(host, grant, frame):
        attempt = f"{len(expected):064x}"
        t0, c0 = time.perf_counter_ns(), time.process_time_ns()
        output = host.infer(frame, attempt)
        elapsed, cpu = time.perf_counter_ns() - t0, time.process_time_ns() - c0
        samples.append(dict(generation=grant.generation, wall_ns=elapsed, cpu_ns=cpu,
                            memory=process_memory()))
        payload = [grant.domain, grant.recipe, [asdict(x) for x in output]]
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                           allow_nan=False).encode()).hexdigest()
        expected.append((attempt, grant.generation, digest))
        return output

    def publish(grant, profile, outputs):
        body = json.dumps([[asdict(d) for d in row] for row in outputs], sort_keys=True,
                          allow_nan=False).encode()
        token = f"{grant.generation:064x}"
        inputs = tuple((k, v) for k, g, v in expected if g == grant.generation)
        bundle = dict(attempt=token, payload=body, inputs=inputs)
        decisions = iter((True, False))
        with _reject(PermissionError, "withdrawn before bundle commit"):
            owner.publish(grant, profile, **bundle, permitted=lambda: next(decisions))
        _check_receipts(journal, expected)
        _require(owner.publish(grant, profile, **bundle, permitted=lambda: True), "bundle")
        _require(not Authority(journal, witness).publish(grant, profile, **bundle, permitted=lambda: True),
                 "bundle retry")
        expected.append(("delivery:" + token, grant.generation, hashlib.sha256(body).hexdigest()))
        with closing(sqlite3.connect(journal)) as db:
            row = db.execute("SELECT payload FROM local_delivery WHERE attempt=?", ("delivery:" + token,))
            _require(row.fetchall() == [(body,)], "bundle readback")
        return bundle

    with tempfile.TemporaryDirectory(prefix="sanvic-detector-") as directory:
        root = Path(directory)
        journal, witness = root / "authority.db", root / "witness.db"
        owner = Authority(journal, witness)
        expires = time.time_ns() + 300_000_000_000
        initial = keep(owner.provision())
        grant = keep(owner.grant(initial, first, expires_ns=expires))
        backup = root / "backup"
        with _reject(ValueError, "missing"), owner.load(grant, first, root / "absent"):
            pass
        missing = keep(owner.inspect())
        _require(missing.reason == "degraded", "missing resource degradation")
        grant = keep(owner.grant(keep(owner.drained(missing)), first, expires_ns=expires))
        corrupt = root / "corrupt"
        with corrupt.open("xb") as stream:
            stream.truncate(detection.MODEL_SIZE_BYTES)
        with _reject(ValueError, "same size corruption"), owner.load(grant, first, corrupt):
            pass
        damaged = keep(owner.inspect())
        _require(damaged.reason == "degraded", "corruption degradation")
        grant = keep(owner.grant(keep(owner.drained(damaged)), first, expires_ns=expires))
        shutil.copyfile(journal, backup)
        with _reject(PermissionError, "recipe"), owner.load(grant, slow, yolox):
            pass
        with owner.load(grant, first, yolox) as host:
            _require(not observe(host, grant, black), "baseline black")
            baseline = observe(host, grant, picture)
            _require(any(d.class_id == 11 for d in baseline), "baseline STOP")
        original = publish(grant, first, [(), baseline])
        # Restore an older backup from the same generation, then the correct one.
        current = root / "current"
        shutil.copyfile(journal, current)
        shutil.copyfile(backup, journal)
        with _reject(PermissionError, "old backup"):
            owner.inspect()
        shutil.copyfile(current, journal)
        _require(owner.inspect() == grant, "verified recovery")
        barrier = interrupt(grant, "replaced")
        idle = keep(owner.drained(barrier))

        owner = Authority(journal, witness)
        new = keep(owner.grant(idle, update, expires_ns=expires))
        with _reject(PermissionError, "late bundle"):
            owner.publish(grant, first, **original, permitted=lambda: True)
        with _reject(PermissionError, "old generation"), owner.load(grant, first, yolox):
            pass
        with owner.load(new, update, nano) as host:
            _require(not observe(host, new, black), "update black")
            second = observe(host, new, picture)  # No positive requirement for NanoDet.
        publish(new, update, [(), second])
        shutil.copyfile(journal, backup)
        barrier = keep(owner.stop(new, "retired"))
        owner = Authority(journal, witness)
        shutil.copyfile(journal, current)
        shutil.copyfile(backup, journal)
        with _reject(PermissionError, "restore after retirement"), owner.load(new, update, nano):
            pass
        shutil.copyfile(current, journal)
        _require(owner.inspect() == barrier, "restart during drain")
        idle = keep(owner.drained(barrier))
        with _reject(PermissionError, "terminal retirement"):
            owner.grant(idle, replace(update, max_forward_ns=10**9), expires_ns=expires)

        limited = keep(owner.grant(idle, slow, expires_ns=expires))
        with owner.load(limited, slow, yolox) as host:
            with _reject(TimeoutError, "budget"):
                host.detect(picture)
        degraded = keep(owner.inspect())
        _require(degraded.reason == "degraded", "persistent degradation")
        idle = keep(owner.drained(degraded))
        restored = keep(owner.grant(idle, first, expires_ns=expires))
        with owner.load(restored, first, yolox) as host:
            _require(observe(host, restored, picture) == baseline, "rollback parity")
            _require(not observe(host, restored, black), "rollback black")
        last = publish(restored, first, [baseline, ()])
        barrier = interrupt(restored, "retired")
        owner = Authority(journal, witness)
        end = keep(owner.drained(barrier))
        with _reject(PermissionError, "retry after terminal retirement"):
            owner.publish(restored, first, **last, permitted=lambda: True)
        with _reject(PermissionError, "reactivation after terminal retirement"):
            owner.grant(end, first, expires_ns=expires)
        # A timed-out domain would also reject the final replay and grant.
        _require(time.time_ns() < expires, "expiry could mask retirement")
        _require(owner.inspect() == end and set(end.retired) == {first.model, update.model},
                 "terminal restart")
        _check_receipts(journal, expected)
    package = Path(detection.__file__).parent
    sources = (Path(__file__), Path(__file__).with_name("physical_host_preflight.py"),
               *(package / name for name in ("detection.py", "nanodet.py", "detector_lifecycle.py",
                                              "corpus_media.py", "synthetic.py", "resources.py")))
    return dict(matrix="offline-opencv-cpu/v3", system=platform.system(), machine=platform.machine(),
                opencv_threads=cv2.getNumThreads(), opencl=cv2.ocl.useOpenCL(),
                bundles=sum(key.startswith("delivery:") for key, _, _ in expected),
                source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
                python=platform.python_version(), opencv=cv2.__version__, numpy=np.__version__,
                profiles=[dict(**asdict(c), sha256=c.model, recipe=c.recipe) for c in (first, update, slow)],
                transitions=changes, committed=len(expected), unexpected=0, samples=samples,
                child="spawn", workers=workers, inputs="generated black+STOP",
                elapsed_ns=time.monotonic_ns() - start)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yolox", type=Path, default=Path("models/public/yolox_s.onnx"))
    parser.add_argument("--nanodet", type=Path, default=Path("models/public/nanodet_m.onnx"))
    parser.add_argument("--report", type=Path, help="New private JSON, requires a clean checkout")
    args = parser.parse_args(argv)
    if args.report is None:
        print(json.dumps(exercise(args.yolox, args.nanodet), sort_keys=True, allow_nan=False))
        return
    revision = checkout_revision()
    _require(revision["sha"] is not None and revision["tracked_changes"] is False
             and revision["untracked_files"] is False, "clean checkout")
    if args.report.exists() or args.report.is_symlink():
        parser.error("Choose a new report path")
    report = exercise(args.yolox, args.nanodet)
    _require(checkout_revision() == revision, "checkout changed")
    payload = json.dumps(dict(report, revision=revision), sort_keys=True, allow_nan=False) + "\n"
    with new_output(args.report) as destination:
        destination.write(payload)
    _require(args.report.read_bytes() == payload.encode(), "report readback")
    print(json.dumps(dict(revision=revision["sha"], sha256=hashlib.sha256(payload.encode()).hexdigest())))


if __name__ == "__main__":
    main()
