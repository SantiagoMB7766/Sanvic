"""Opt-in local capture with one supervised decoder and no frame queue."""

from collections.abc import Generator, Iterator
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, field
import socket
from threading import Event
import time
from typing import Callable, ContextManager

import numpy as np

from ._capture_process import CaptureFault, CaptureProcess, send_header
from .images import bgr_frame_size
from .sources import CaptureDiagnostics, CaptureOptions, VideoSource, _InvalidFrame, open_source


_RETRYABLE = {
    "open_failed", "read_failed", "invalid_frame", "worker_disconnected",
    "incomplete_message", "open_timeout", "read_timeout",
}
_END_REASONS = {"duration_limit", "likely_eof", "possible_truncation", "eof_or_decode_failure"}
_SourceFactory = Callable[[str, float], ContextManager[VideoSource]]


@dataclass(frozen=True, slots=True)
class CaptureGap:
    start_seconds: float
    end_seconds: float | None
    known_lost_frames: int
    unknown_loss: bool


@dataclass(slots=True)
class SupervisedDiagnostics(CaptureDiagnostics):
    state: str = "starting"
    last_error: str | None = None
    open_failures: int = 0
    failed_reads: int = 0
    close_failures: int = 0
    retries: int = 0
    known_lost_frames: int = 0
    unknown_loss: bool = False
    recovery_wall_seconds: float = 0.0
    error_counts: dict[str, int] = field(default_factory=dict)
    gaps: list[CaptureGap] = field(default_factory=list)


def _serve_frames(channel: socket.socket, stream: VideoSource, limit: int) -> bool:
    diagnostics = stream.diagnostics
    iterator = iter(stream.frames)
    estimated = 0
    terminal = False
    while True:
        command = channel.recv(1)
        if command == b"Q":
            return True
        if command != b"N" or terminal:
            return False
        try:
            timestamp, frame = next(iterator)
        except StopIteration:
            send_header(
                channel, kind="end",
                reason=diagnostics.termination if diagnostics else "duration_limit",
                decoded=diagnostics.decoded_frames if diagnostics else None,
            )
            terminal = True
            continue
        except _InvalidFrame:
            send_header(channel, kind="fault", code="invalid_frame")
            terminal = True
            continue
        except Exception:
            send_header(channel, kind="fault", code="read_failed")
            terminal = True
            continue
        try:
            height, width = bgr_frame_size(frame)
        except ValueError:
            send_header(channel, kind="fault", code="invalid_frame")
            terminal = True
            continue
        if frame.nbytes > limit:
            send_header(channel, kind="fault", code="frame_limit")
            terminal = True
            continue
        estimates_now = diagnostics.estimated_timestamp_frames if diagnostics else 0
        send_header(
            channel, kind="frame", timestamp=timestamp, width=width, height=height,
            timestamp_quality=(
                "estimated" if estimates_now > estimated else "backend" if diagnostics else "synthetic"
            ),
        )
        estimated = estimates_now
        payload = np.ascontiguousarray(frame)
        channel.sendall(memoryview(payload).cast("B"))
        del frame, payload


def _worker(channel: socket.socket, factory: _SourceFactory, source: str, seconds: float, limit: int) -> None:
    try:
        with ExitStack() as stack:
            try:
                stream = stack.enter_context(factory(source, seconds))
            except Exception:
                send_header(channel, kind="fault", code="open_failed")
                return
            diagnostics = stream.diagnostics
            send_header(
                channel, kind="opened", source_kind=stream.kind,
                backend=diagnostics.backend if diagnostics else None,
                fps=diagnostics.reported_fps if diagnostics else None,
                declared=diagnostics.declared_frames if diagnostics else None,
            )
            orderly = _serve_frames(channel, stream, limit)
    except Exception:
        send_header(channel, kind="fault", code="close_failed")
        return
    if orderly:
        send_header(channel, kind="closed")


class _CaptureSession:
    def __init__(
        self, source: str, seconds: float, options: CaptureOptions,
        cancel: Event | None, factory: _SourceFactory,
    ) -> None:
        self.source, self.seconds, self.options = source, seconds, options
        self.cancel = cancel
        self.factory = factory
        self.diagnostics = SupervisedDiagnostics()
        self.worker: CaptureProcess | None = None
        self.kind: str | None = None
        self.start_time: float | None = None
        self.last_timestamp: float | None = None
        self.recovery_start: float | None = None
        self.gap_known = 0
        self.gap_unknown = False

    def _deadline(self, timeout: float, timeout_code: str) -> tuple[float, str]:
        deadline = time.monotonic() + timeout
        if self.recovery_start is not None:
            end = self.recovery_start + self.options.recovery_timeout
            if end <= deadline:
                deadline, timeout_code = end, "recovery_timeout"
        if self.options.simulated_live and self.start_time is not None:
            end = self.start_time + self.seconds
            if end <= deadline:
                return end, "duration_limit"
        return deadline, timeout_code

    def _record_error(self, code: str) -> None:
        counts = self.diagnostics.error_counts
        counts[code] = counts.get(code, 0) + 1
        self.diagnostics.last_error = code

    def _close_worker(self, graceful: bool) -> None:
        worker = self.worker
        if worker is None:
            return
        try:
            if graceful:
                cancel = self.cancel
                worker.close(
                    self.options.close_timeout, cancel if cancel and not cancel.is_set() else None
                )
            else:
                worker.abort()
        except CaptureFault as exc:
            if exc.code != "worker_not_reaped":
                self.worker = None
            if exc.code == "cancelled":
                raise
            self.diagnostics.close_failures += 1
            code = (
                "worker_not_reaped" if exc.code == "worker_not_reaped"
                else "close_timeout" if exc.code == "timeout" else "close_failed"
            )
            self._record_error(code)
            raise CaptureFault(code) from None
        self.worker = None

    def _open(self) -> None:
        deadline, expiry = self._deadline(self.options.open_timeout, "open_timeout")
        try:
            CaptureProcess._remaining(deadline, self.cancel)
            try:
                self.worker = CaptureProcess(
                    _worker, (self.factory, self.source, self.seconds, self.options.max_frame_bytes)
                )
            except OSError:
                raise CaptureFault("open_failed") from None
            header = self.worker.header(deadline, self.cancel)
        except CaptureFault as exc:
            if exc.code == "timeout":
                raise CaptureFault(expiry) from None
            raise
        if header == {"kind": "fault", "code": "open_failed"}:
            raise CaptureFault("open_failed")
        kind, fps = header.get("source_kind"), header.get("fps")
        backend, declared = header.get("backend"), header.get("declared")
        if (
            header.get("kind") != "opened"
            or not isinstance(kind, str)
            or (self.kind is not None and kind != self.kind)
            or (backend is not None and not isinstance(backend, str))
            or (fps is not None and not (type(fps) in (float, int) and 0 < fps <= 1e6))
            or (declared is not None and not (type(declared) is int and 0 < declared < 2**53))
        ):
            raise CaptureFault("invalid_message")
        self.kind = kind
        self.diagnostics.backend = backend
        self.diagnostics.reported_fps = fps
        self.diagnostics.declared_frames = declared
        if self.start_time is None:
            self.start_time = time.monotonic()
        self.diagnostics.state = "online"

    def _finish_gap(self, end: float | None) -> None:
        if self.recovery_start is None:
            return
        self.diagnostics.gaps.append(CaptureGap(
            self.last_timestamp or 0.0, end, self.gap_known, self.gap_unknown
        ))
        self.diagnostics.recovery_wall_seconds += time.monotonic() - self.recovery_start
        self.recovery_start = None
        self.gap_known = 0
        self.gap_unknown = False

    def _stop(self, reason: str) -> None:
        self.diagnostics.termination = reason
        self.diagnostics.state = "stopped"

    def _failure(self, fault: CaptureFault, *, opening: bool) -> bool:
        code = fault.code
        if code in ("cancelled", "duration_limit"):
            self._close_worker(graceful=False)
            self._stop(code)
            return False
        if opening:
            self.diagnostics.open_failures += 1
        else:
            self.diagnostics.failed_reads += 1
        self._record_error(code)
        self.diagnostics.state = "degraded"
        if self.options.simulated_live and self.recovery_start is None:
            self.recovery_start = time.monotonic()
        terminal_reply = not opening and code in ("read_failed", "invalid_frame", "frame_limit")
        try:
            self._close_worker(graceful=terminal_reply)
        except CaptureFault as exc:
            if exc.code == "worker_not_reaped":
                raise
        known = int(code in ("invalid_frame", "frame_limit"))
        unknown = self.options.simulated_live or code in (
            "read_failed", "read_timeout", "worker_disconnected", "incomplete_message", "invalid_message",
        )
        self.diagnostics.known_lost_frames += known
        self.diagnostics.unknown_loss |= unknown
        if self.options.simulated_live:
            self.gap_known += known
            self.gap_unknown |= unknown
        if (
            not self.options.simulated_live
            or code not in _RETRYABLE
            or self.diagnostics.retries >= self.options.max_retries
        ):
            self.diagnostics.termination = code
            self.diagnostics.state = "offline"
            raise fault
        pause = min(
            self.options.backoff_initial * 2**self.diagnostics.retries,
            self.options.backoff_max,
        )
        self.diagnostics.state = "reconnecting"
        backoff_end, expiry = self._deadline(pause, "retry")
        delay = max(0.0, backoff_end - time.monotonic())
        if self.cancel is None:
            time.sleep(delay)
        elif self.cancel.wait(delay):
            self._stop("cancelled")
            return False
        if expiry == "duration_limit":
            self._stop("duration_limit")
            return False
        if expiry == "recovery_timeout":
            self._record_error(expiry)
            self.diagnostics.termination = expiry
            self.diagnostics.state = "offline"
            raise CaptureFault(expiry)
        self.diagnostics.retries += 1
        return True

    def start(self) -> bool:
        while True:
            try:
                self._open()
                return True
            except CaptureFault as exc:
                if not self._failure(exc, opening=True):
                    return False

    def _read(self, worker: CaptureProcess) -> tuple[float, np.ndarray] | None:
        start = time.monotonic()
        deadline, expiry = self._deadline(self.options.read_timeout, "read_timeout")
        # If a healthy child is idle when the session expires, release it
        # cooperatively instead of terminating it with an outstanding read.
        if expiry == "duration_limit" and deadline <= start:
            self._stop("duration_limit")
            return None
        try:
            worker.request(b"N", deadline, self.cancel)
            self.diagnostics.read_calls += 1
            try:
                return self._receive(worker, deadline)
            finally:
                elapsed = time.monotonic() - start
                self.diagnostics.read_wall_seconds += elapsed
                self.diagnostics.max_read_wall_seconds = max(self.diagnostics.max_read_wall_seconds, elapsed)
        except CaptureFault as exc:
            if exc.code == "timeout":
                raise CaptureFault(expiry) from None
            raise

    def _receive(self, worker: CaptureProcess, deadline: float) -> tuple[float, np.ndarray] | None:
        header = worker.header(deadline, self.cancel)
        kind = header.get("kind")
        if kind == "fault" and header.get("code") in ("read_failed", "invalid_frame", "frame_limit"):
            raise CaptureFault(header["code"])
        if kind == "end":
            reason, decoded = header.get("reason"), header.get("decoded")
            if not isinstance(reason, str) or reason not in _END_REASONS or (
                decoded is not None
                and (
                    type(decoded) is not int
                    or decoded < 0
                    or (
                        not self.options.simulated_live
                        and not self.diagnostics.decoded_frames
                        <= decoded <= self.diagnostics.decoded_frames + 1
                    )
                )
            ):
                raise CaptureFault("invalid_message")
            if decoded is not None and not self.options.simulated_live:
                self.diagnostics.decoded_frames = decoded
            if reason in ("possible_truncation", "eof_or_decode_failure"):
                self.diagnostics.unknown_loss = True
            self._stop(reason)
            return None
        width, height = header.get("width"), header.get("height")
        timestamp = header.get("timestamp")
        quality = header.get("timestamp_quality")
        if (
            kind != "frame"
            or type(width) is not int or type(height) is not int
            or width < 1 or height < 1
            or quality not in ("estimated", "backend", "synthetic")
            or not (type(timestamp) is int or type(timestamp) is float)
            or not 0 <= timestamp < self.seconds
        ):
            raise CaptureFault("invalid_message")
        size = width * height * 3
        if size > self.options.max_frame_bytes:
            raise CaptureFault("invalid_message")
        # This is the only frame buffer, owned by the returned array. No shared
        # slot can overwrite a frame retained by the existing consumer.
        data = worker.receive(size, deadline, self.cancel)
        if self.options.simulated_live:
            assert self.start_time is not None
            timestamp = time.monotonic() - self.start_time
        elif self.last_timestamp is not None and timestamp < self.last_timestamp:
            raise CaptureFault("invalid_message")
        self.diagnostics.decoded_frames += 1
        if self.options.simulated_live and timestamp >= self.seconds:
            self.diagnostics.known_lost_frames += 1
            self._stop("duration_limit")
            return None
        self.diagnostics.backend_timestamp_frames += int(quality == "backend")
        self.diagnostics.estimated_timestamp_frames += int(quality == "estimated")
        self._finish_gap(timestamp)
        self.last_timestamp = timestamp
        return timestamp, np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)

    def frames(self) -> Generator[tuple[float, np.ndarray], None, None]:
        while self.worker is not None:
            try:
                frame = self._read(self.worker)
            except CaptureFault as exc:
                if not self._failure(exc, opening=False) or not self.start():
                    return
                continue
            if frame is None:
                return
            yield frame
            del frame

    def close(self) -> None:
        try:
            self._close_worker(graceful=True)
        except CaptureFault as exc:
            if exc.code == "cancelled":
                self._stop("cancelled")
                return
            self.diagnostics.termination = exc.code
            self.diagnostics.state = "offline"
            raise
        finally:
            self._finish_gap(None)
        if self.diagnostics.state == "online":
            self._stop("consumer_stopped")


@contextmanager
def open_supervised(
    source: str, seconds: float, options: CaptureOptions, cancel: Event | None = None,
    *, factory: _SourceFactory = open_source,
) -> Iterator[VideoSource]:
    run = _CaptureSession(source, seconds, options, cancel, factory)
    frames = run.frames()
    try:
        if not run.start():
            raise CaptureFault(run.diagnostics.termination)
        assert run.kind is not None
        yield VideoSource(run.kind, frames, run.diagnostics)
    except BaseException:
        try:
            run.close()
        except CaptureFault as exc:
            if exc.code == "worker_not_reaped":
                raise
        raise
    else:
        run.close()
    finally:
        frames.close()
