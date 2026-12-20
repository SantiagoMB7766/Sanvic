"""Opt-in O03 CPU run on three fixed drawings. Run in a dedicated process."""
import argparse
from contextlib import contextmanager, closing
from dataclasses import asdict
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import cv2
import numpy as np

from sanvic import detection
from sanvic.detector_lifecycle import Authority, Candidate
from sanvic.offline_visual_roi import VisualRoiProjection
from tools import o03_media
from tools.archive_cost import instrument, resident, summarize
from tools.o03_probe import environment
from tools.visual_crossing_execute import ArchiveProfile
from tools.visual_delivery import run_local_archive


FILES = {
    "A": "85ef3666124470f51e43e095250cc0509e4ba5db1b5d84fdd4f44a8dbd7af7eb",
    "B": "262bebd3ae1bbb29ec7ab1a7a184f2ca15cecee3d36604b5552b8c666b2d3c4f",
    "C": "4b73217f978b15696dd4c0c812c374976e52f1b2e7224f71edb18bca59da13e2",
}
_CHILD = [sys.executable, "-IB", o03_media.__file__]
_NS = 10**9


def _save(path, value):
    with path.open("x", encoding="utf-8") as dest:
        json.dump(value, dest, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _generate(root, clip):
    path = root / (clip + ".mov")
    offset = o03_media.pattern(clip)
    frames = {x: np.rot90(o03_media.drawn_bottle(x))[:, :, ::-1].tobytes() for x in set(offset)}
    subprocess.run([*_CHILD, "encode", path], input=b"".join(frames[x] for x in offset),
                   timeout=30, check=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != FILES[clip]:
        raise ValueError(f"Different generated MOV {clip}: {digest}")
    # Fixed camera from the synthetic ROI test; no measured calibration.
    h = np.array([[.001, 1.4618585236136782e-05, -.07350043487310051],
                  [6.123233995736767e-20, .0009358387366324438, -.4435385239370692],
                  [2.7985907774650042e-39, 2.923717047227368e-07, .0009299913025379893]])
    projection = VisualRoiProjection((h,), native_size=(240, 180), grid_size=(240, 180),
                                     point_height_mm=0, camera_height_mm=(970., 1030.),
                                     body_degrees=(16., 18.))
    pts = tuple(i * 24 for i in range(len(offset)))
    seed = (96, 88, 134, 130)
    metadata = (offset, seed, h.tolist())
    hashes = tuple(hashlib.sha256(json.dumps(m).encode()).hexdigest() for m in metadata)
    return ArchiveProfile(clip, path.name, path.stat().st_size, digest, (180, 240), -90,
                          (240, 180), pts, tuple(i * 40_000_000 for i in range(len(offset))),
                          Fraction(1, 600), seed, projection, hashes)


class _Reader:
    def __init__(self):
        self.pid = None
        self.cpu = None

    @contextmanager
    def open(self, handle):
        with subprocess.Popen([*_CHILD, "decode"], stdin=handle, stdout=subprocess.PIPE) as child:
            self.pid = child.pid
            try:
                src = child.stdout
                if json.loads(src.readline(512)) != ["19.1.0", 1, 600]:
                    raise ValueError("Invalid decoder profile")
                stream = SimpleNamespace(time_base=Fraction(1, 600))

                def decode(selected):
                    if selected is not stream:
                        raise ValueError("Invalid stream")
                    for _ in range(64):
                        w, h, pts, num, den, digest = json.loads(src.readline(512))
                        raw = src.read(180 * 240 * 3)
                        if (w, h) != (180, 240) or hashlib.sha256(raw).hexdigest() != digest:
                            raise ValueError("Invalid frame")

                        def pixels(*, format, data=raw):
                            if format != "bgr24":
                                raise ValueError("Invalid format")
                            return np.frombuffer(data, np.uint8).reshape((240, 180, 3))

                        yield SimpleNamespace(width=w, height=h, pts=pts, time_base=Fraction(num, den),
                                              to_ndarray=pixels)
                    end, self.cpu = json.loads(src.readline(512))
                    if end != "closed" or src.read(1) or child.wait(timeout=10) != 0:
                        raise ValueError("Invalid EOF")

                yield SimpleNamespace(streams=SimpleNamespace(video=[stream]), decode=decode)
            finally:
                self.pid = None
                if child.poll() is None:
                    child.kill()


@contextmanager
def _monitor(host, reader, deadline):
    import psutil

    stop = threading.Event()
    samples = []

    def sample():
        while not stop.is_set():
            start = time.perf_counter_ns()
            main = host.memory_info().rss
            pid = reader.pid
            try:
                child = psutil.Process(pid).memory_info().rss if pid else 0
            except psutil.NoSuchProcess:
                child = 0
            samples.append((start, time.perf_counter_ns(), main, child))
            if main + child >= 4 * 2**30 or start >= deadline:
                os._exit(124)  # Dedicated worker only; never produce a success record.
            stop.wait(.025)

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    try:
        yield samples
    finally:
        stop.set()
        thread.join(timeout=3)
        if thread.is_alive():
            raise RuntimeError("Sampler failed to stop")


def _one(root, folder, model, profile, revision, host, deadline):
    folder.mkdir()
    if shutil.disk_usage(root).free < 2**30:
        raise RuntimeError("Low disk space")
    reader = _Reader()
    owner = Authority(folder / "journal.db", folder / "anchor.db")
    candidate = Candidate(detection.MODEL_ID)
    attempt = secrets.token_hex(32)
    limit = min(deadline, time.perf_counter_ns() + 120 * _NS)
    grant = owner.grant(owner.provision(), candidate, expires_ns=time.time_ns() + 120 * _NS)
    begin = time.time_ns()
    try:
        with _monitor(host, reader, limit) as samples, instrument() as trace:
            start = time.perf_counter_ns()
            created = run_local_archive(
                root, profile, owner, grant, candidate, model, reader.open, attempt=attempt,
                revision=revision, decoder_version="19.1.0",
                permitted=lambda: time.perf_counter_ns() < limit,
                witness_sink=lambda seal: _save(folder / "seal.json", asdict(seal)))
            ack = time.perf_counter_ns()
        end = time.time_ns()
        if created is not True or reader.cpu is None:
            raise RuntimeError("Missing new delivery or EOF")
    finally:
        idle = owner.drained(owner.stop(grant, "retired"))
        if owner.inspect() != idle:
            raise RuntimeError("Failed retirement")
    with closing(sqlite3.connect(owner.journal.as_uri() + "?mode=ro", uri=True)) as db:
        (raw,), = db.execute("SELECT payload FROM local_delivery")
    doc = json.loads(raw)
    stages = summarize(trace.events)
    rss = resident(samples)
    used = stages["archive"]["cpu_ns"]["sum"] + reader.cpu
    elapsed = ack - start
    handles = host.num_handles() if sys.platform == "win32" else host.num_fds()
    if (doc["closure"]["detector_calls"] != 64 or len(doc["frames"]) != 64
            or elapsed > 67 * _NS or used > 2 * elapsed or rss["simultaneous"] > 2**31
            or host.children() or time.perf_counter_ns() >= deadline):
        raise RuntimeError("Incomplete file, resource or latency limit")
    _save(folder / "run.json", dict(clip=profile.clip, pid=os.getpid(), grant=asdict(grant),
                                   attempt=attempt, start=start, ack=ack, begin=begin, end=end,
                                   reader_cpu=reader.cpu, samples=samples, events=trace.events,
                                   handles=handles, rss=host.memory_info().rss,
                                   payload=hashlib.sha256(raw).hexdigest()))
    return elapsed, (doc["frames"], doc["closure"])


def run(model: Path, root: Path, sustained: bool) -> None:
    """Run one round or the preregistered sustained schedule; no media inputs."""
    import psutil

    cv2.setNumThreads(0)
    cv2.ocl.setUseOpenCL(False)
    env = environment()
    rev = env["revision"]
    if not rev["sha"] or rev["tracked_changes"] is not False or rev["untracked_files"] is not False:
        raise RuntimeError("Use a clean checkout and keep results outside it")
    root.mkdir(mode=0o700)
    host = psutil.Process()
    _save(root / "plan.json", dict(protocol="O03-r1", environment=env, psutil=psutil.__version__,
                                   memory=psutil.virtual_memory().total, sustained=sustained,
                                   files=FILES, model=detection.MODEL_SHA256, pid=host.pid))
    profiles = {clip: _generate(root, clip) for clip in FILES}
    started = time.perf_counter_ns()
    deadline = started + 2400 * _NS
    total = 0
    control = {}
    for r in range(120):
        for clip in ("ABC", "BCA", "CAB")[r % 3]:
            elapsed, result = _one(root, root / f"{r:03}{clip}", model, profiles[clip], rev["sha"],
                                   host, deadline)
            if result != control.setdefault(clip, result):
                raise ValueError("Local drift")
            total += elapsed
        print(f"round={r+1} processing_ns={total}", flush=True)
        if not sustained or (total >= 1800 * _NS and r >= 5):
            _save(root / "end.json", dict(start=started, end=time.perf_counter_ns(),
                                         processing=total, rounds=r + 1))
            return
    raise RuntimeError("Insufficient duration")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--sustained", action="store_true")
    args = parser.parse_args()
    run(args.model.resolve(), args.out.resolve(), args.sustained)
