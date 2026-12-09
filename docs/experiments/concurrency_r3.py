"""Laboratory-only concurrent scheduler; no product entry point imports this."""

import ctypes
import hashlib
import json
import multiprocessing
import os
import resource
import signal
import socket
import time
import tracemalloc
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from sanvic._capture_process import CaptureFault, CaptureProcess, send_header


MAX_ROWS = 4096
MAX_LATE = 512
MAX_EXPORT = 512 * 1024
MAX_REPLY = 32 * 1024
NS = 1_000_000_000
CLOSE_TIMEOUT = 0.1
REPLY_TIMEOUT = 10
TERMINALS = (
    "result", "empty", "replaced", "cadence", "queue", "abstain", "failed",
    "invalidated", "censored",
)


def json_bytes(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def write_trace(path, report):
    payload = json_bytes(report)
    if len(payload) > MAX_EXPORT:
        report = {"error": "trace_budget", "omitted_export_bytes": len(payload)}
        payload = json_bytes(report)
    with path.open("xb") as handle:
        handle.write(payload)


def proc_memory(pid):
    status = Path(f"/proc/{pid}/status")
    values = {}
    for line in status.read_text().splitlines():
        name, _, value = line.partition(":")
        if name in {"VmRSS", "VmHWM"}:
            values[name] = int(value.split()[0]) * 1024
    return values.get("VmRSS", 0), values.get("VmHWM", 0)


class TimedNet:
    """Time the real native forward while retaining the existing detector path."""

    def __init__(self, net):
        self.net = net
        self.blob_bytes = self.output_bytes = 0
        self.begin = self.end = 0

    def setInput(self, blob):
        self.blob_bytes = blob.nbytes
        self.net.setInput(blob)

    def forward(self):
        self.begin = time.monotonic_ns()
        output = self.net.forward()
        self.end = time.monotonic_ns()
        self.output_bytes = output.nbytes
        return output


def make_detector(model):
    import cv2

    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
        raise RuntimeError("unexpected OpenCV execution settings")
    if model is None:
        return None
    from sanvic.detection import YoloXDetector

    detector = YoloXDetector(model)
    detector._net = TimedNet(detector._net)
    return detector


def infer(detector, frame, injected_forward=None):
    if detector is None:
        begin = time.monotonic_ns()
        if injected_forward is not None:
            injected_forward()
        return dict(begin=begin, end=time.monotonic_ns(), frame_hash=digest(frame), objects=[],
                    blob_bytes=0, output_bytes=0)
    frame_hash = digest(frame)
    objects = detector.detect(frame)
    net = detector._net
    return dict(
        begin=net.begin, end=net.end, frame_hash=frame_hash,
        objects=[[obj.class_id, list(obj.box_xyxy), obj.score, obj.score >= 0.4]
                 for obj in objects],
        blob_bytes=net.blob_bytes, output_bytes=net.output_bytes,
    )


def regression_source(scene):
    from sanvic.synthetic import frames, object_scene_reference, stop_sign_frames

    generate = stop_sign_frames if scene == "stop" else frames
    boxes = []
    if scene == "stop":
        for obj in object_scene_reference("static", 0):
            boxes.append(dict(class_id=obj.class_id, box=list(asdict(obj.box).values())))
    return generate(4), boxes


def worker(channel, storage, shape, model, mode, gate, scene, warmup):
    import cv2

    tracemalloc.start()
    detector = make_detector(model)
    slots = np.frombuffer(storage, dtype=np.uint8).reshape((2, *shape))
    ready = {"kind": "ready", "threads": cv2.getNumThreads()}
    if scene is not None:
        frames, boxes = regression_source(scene)
        _, template = next(frames)
        np.copyto(slots[0], template, casting="no")
        # Release both generator and template before native initialization.
        del frames, template
        ready.update(environment=environment(), boxes=boxes, template_hash=digest(slots[0]))
        if warmup:
            wall_before, cpu_before = time.monotonic_ns(), time.process_time_ns()
            detector.detect(slots[0])
            ready.update(warmup_wall_ns=time.monotonic_ns() - wall_before,
                         warmup_cpu_ns=time.process_time_ns() - cpu_before)
    slots.flags.writeable = False
    if mode == "kill":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)

    def blocked_forward():
        gate.sendall(b"I")
        # A real blocking syscall independent of the supervised command channel.
        if gate.recv(1) != b"R":
            raise OSError("probe gate closed")

    send_header(channel, **ready)
    while command := channel.recv(1):
        if command == b"Q":
            send_header(channel, kind="closed")
            return
        if command not in (b"0", b"1"):
            return
        if mode == "error":
            blocked_forward()
            send_header(channel, kind="failed")
            continue
        injected = blocked_forward if mode in ("gate", "terminate", "kill") else None
        result = infer(detector, slots[int(command)], injected)
        payload = json_bytes(dict(
            **result, python_peak=tracemalloc.get_traced_memory()[1],
            child_cpu=time.process_time(),
        ))
        if len(payload) > MAX_REPLY:
            send_header(channel, kind="trace_budget")
            return
        send_header(channel, kind="result", size=len(payload))
        channel.sendall(payload)


class SupervisedWorker:
    def __init__(self, shape, model=None, mode="normal", *, scene=None, warmup=False):
        context = multiprocessing.get_context("spawn")
        self.storage = context.RawArray(ctypes.c_ubyte, 2 * int(np.prod(shape)))
        self.slots = np.frombuffer(self.storage, dtype=np.uint8).reshape((2, *shape))
        self.gate = None
        if mode == "normal":
            self.guard = CaptureProcess(worker, (self.storage, shape, model, mode, None, scene, warmup))
        else:
            self.gate, peer = socket.socketpair()
            try:
                with peer:
                    self.guard = CaptureProcess(worker, (self.storage, shape, model, mode, peer, scene, warmup))
            except BaseException:
                self.gate.close()
                raise
        self.pid = self.guard.process.pid
        self.closed = None
        self.ipc_bytes = 0
        self.last_cpu = self.python_peak = 0
        self.child_hwm = 0
        # CaptureProcess closes its multiprocessing handle after the join.
        # Observe exitcode and channel at that boundary rather than polling a PID.
        process = self.guard.process
        close_handle = process.close

        def verify_exit():
            self.closed = dict(
                exitcode=process.exitcode, alive=process.is_alive(),
                channel_closed=self.guard.channel.fileno() == -1,
            )
            close_handle()

        process.close = verify_exit
        try:
            ready = self.guard.header(time.monotonic() + 30, None)
            if ready.get("kind") != "ready" or ready.get("threads") != 1:
                raise RuntimeError("worker failed startup")
            self.ready = ready
        except BaseException:
            try:
                self.guard.abort()
            finally:
                if self.gate is not None:
                    self.gate.close()
            raise

    def wait_entered(self):
        self.gate.settimeout(5)
        return self.gate.recv(1) == b"I"

    def release(self):
        self.gate.sendall(b"R")

    def start(self, slot):
        self.guard.request(str(slot).encode("ascii"), time.monotonic() + 1, None)
        self.ipc_bytes += 1

    def result(self, wait=0):
        if not self.guard.selector.select(wait):
            return None
        deadline = time.monotonic() + REPLY_TIMEOUT
        header = self.guard.header(deadline, None)
        self.ipc_bytes += 4 + len(json_bytes(header))
        if header == {"kind": "failed"}:
            return {"failed": True}
        if header.get("kind") == "trace_budget":
            raise RuntimeError("trace_budget")
        size = header.get("size")
        if header.get("kind") != "result" or type(size) is not int or not 0 < size <= MAX_REPLY:
            raise CaptureFault("invalid_message")
        self.ipc_bytes += size
        result = json.loads(self.guard.receive(size, deadline, None))
        self.python_peak = max(self.python_peak, result.pop("python_peak"))
        self.last_cpu = result.pop("child_cpu")
        return result

    def rss(self):
        current, peak = proc_memory(self.pid)
        self.child_hwm = max(self.child_hwm, peak)
        return current

    def close(self):
        if self.closed is not None:
            return self.closed
        started = time.monotonic_ns()
        fault = None
        try:
            children = Path(f"/proc/{self.pid}/task/{self.pid}/children").read_text().split()
            self.rss()
        except FileNotFoundError:
            children = []
        try:
            self.guard.close(CLOSE_TIMEOUT)
        except CaptureFault as exc:
            fault = exc.code
        finally:
            if self.gate is not None:
                self.gate.close()
        elapsed = time.monotonic_ns() - started
        child_reaped = False
        if self.closed is not None:
            try:
                os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:
                child_reaped = True
        return dict(
            **(self.closed or {}),
            fault=fault, elapsed_ns=elapsed, reaped=child_reaped,
            pid_absent=not Path(f"/proc/{self.pid}").exists(),
            descendants=children, probe_gate_closed=self.gate is None or self.gate.fileno() == -1,
        )


@dataclass
class Offer:
    session: str
    index: int
    timestamp: int
    offered: int
    admitted: int | None = None
    published: int | None = None
    cause: str | None = None
    hash: str | None = None
    result: dict | None = None
    slot: int | None = None

    def finish(self, cause):
        if self.cause is not None or cause not in TERMINALS:
            raise RuntimeError("invalid terminal transition")
        self.cause = cause


class Scheduler:
    def __init__(self, worker=None):
        self.worker = worker
        self.active = self.pending = self.visible = None
        self.rows = []
        self.late = []
        self.late_count = self.copies = 0
        self.session = "regression"
        self.closing = False

    def offer(self, index, timestamp, offered, loan, *, abstain=False):
        if len(self.rows) >= MAX_ROWS:
            raise RuntimeError("trace_budget")
        self.visible = None
        row = Offer(self.session, index, timestamp, offered)
        self.rows.append(row)
        if self.closing:
            row.finish("censored")
        elif abstain:
            row.finish("abstain")
        else:
            # Reuse the pending slot before copying; never allocate a third.
            if self.pending is not None:
                self.pending.finish("replaced")
            row.slot = 0 if self.active is None else 1 - self.active.slot
            row.hash = digest(loan)
            np.copyto(self.worker.slots[row.slot], loan, casting="no")
            self.copies += 1
            self.pending = row
            self.dispatch()
        return row

    def dispatch(self):
        if not self.closing and self.active is None and self.pending is not None:
            row, self.pending = self.pending, None
            row.admitted = time.monotonic_ns()
            self.active = row
            self.worker.start(row.slot)

    def collect(self, wait=0):
        if self.active is None:
            return False
        result = self.worker.result(wait)
        if result is None:
            return False
        row, self.active = self.active, None
        self.publish(row, result)
        self.dispatch()
        return True

    def publish(self, row, result):
        if self.closing or self.session != row.session:
            self.late_count += 1
            if len(self.late) < MAX_LATE:
                self.late.append((row.session, row.index))
            if row.cause is None:
                row.finish("invalidated")
        elif result.get("failed"):
            self.visible = None
            row.finish("failed")
        else:
            if row.hash != result["frame_hash"] or not (
                row.offered <= row.admitted <= result["begin"] <= result["end"]
            ):
                raise RuntimeError("worker received a different frame or invalid timing")
            row.published = time.monotonic_ns()
            row.result = result
            row.finish("result" if result["objects"] else "empty")
            self.visible = (row.session, row.index, row.timestamp) if result["objects"] else None

    def invalidate(self, new_session=None):
        self.closing = True
        self.visible = None
        cause = "censored" if new_session is None else "invalidated"
        if self.pending is not None:
            self.pending.finish(cause)
            self.pending = None
        if self.active is not None:
            self.active.finish(cause)

    def reset(self, worker, session):
        if (self.active is not None or self.pending is not None or
                not self.worker.closed or self.worker.closed["alive"]):
            raise RuntimeError("previous worker not collected")
        self.worker, self.session, self.closing = worker, session, False


def environment():
    import cv2

    return {
        "kernel": os.uname().release, "affinity": sorted(os.sched_getaffinity(0)),
        "opencv": cv2.__version__, "numpy": np.__version__,
        "requested_threads": 1, "reported_threads": cv2.getNumThreads(),
        "opencl": cv2.ocl.useOpenCL(),
    }


def peak_rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
