"""Private, deadline-bounded transport for a single capture worker."""

from contextlib import ExitStack, suppress
import json
import multiprocessing
import os
import selectors
import socket
from threading import Event, Thread
import time
from typing import Callable


_HEADER_LIMIT = 4096
_SOCKET_BUFFER_BYTES = 256 * 1024
_CANCEL_INTERVAL = 0.025
_REAP_SECONDS = 0.5


class CaptureFault(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(f"Supervised capture: {code}")
        self.code = code


def _exit_with_parent() -> None:
    # spawn exposes a process sentinel on all supported platforms. A separate
    # worker-local thread can observe it while OpenCV is in a native call.
    parent = multiprocessing.parent_process()
    if parent is not None:
        parent.join()
        os._exit(1)


def _child_run(channel: socket.socket, worker: Callable, args: tuple) -> None:
    with channel:
        Thread(target=_exit_with_parent, daemon=True).start()
        try:
            worker(channel, *args)
        except OSError:
            # The supervisor may have cancelled while the child was sending.
            pass


def send_header(channel: socket.socket, **values: object) -> None:
    header = json.dumps(values, allow_nan=False, separators=(",", ":")).encode("ascii")
    if not 0 < len(header) <= _HEADER_LIMIT:
        raise CaptureFault("invalid_message")
    channel.sendall(len(header).to_bytes(4, "big") + header)


class CaptureProcess:
    """One local child and one socket; never wait on a blocking frame read."""

    def __init__(self, worker: Callable, args: tuple) -> None:
        with ExitStack() as setup:
            self.channel, peer = socket.socketpair()
            setup.callback(self.channel.close)
            with peer:
                # Bound kernel buffering independently of the frame limit, but
                # allow larger chunks than a typical local socket's default.
                for endpoint, option in (
                    (peer, socket.SO_SNDBUF), (self.channel, socket.SO_RCVBUF)
                ):
                    with suppress(OSError):
                        endpoint.setsockopt(socket.SOL_SOCKET, option, _SOCKET_BUFFER_BYTES)
                self.selector = setup.enter_context(selectors.DefaultSelector())
                self.process = multiprocessing.get_context("spawn").Process(
                    target=_child_run, args=(peer, worker, args), daemon=True
                )
                self.channel.setblocking(False)
                self.selector.register(self.channel, selectors.EVENT_READ)
                try:
                    self.process.start()
                except BaseException:
                    self.abort()
                    raise
            setup.pop_all()

    @staticmethod
    def _remaining(deadline: float, cancel: Event | None) -> float:
        if cancel is not None and cancel.is_set():
            raise CaptureFault("cancelled")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise CaptureFault("timeout")
        return remaining

    def request(self, command: bytes, deadline: float, cancel: Event | None) -> None:
        self._remaining(deadline, cancel)
        try:
            # Only one single-byte command is outstanding. Fail closed if its
            # channel is no longer writable instead of blocking the supervisor.
            if self.channel.send(command) != 1:
                raise CaptureFault("worker_disconnected")
        except OSError:
            raise CaptureFault("worker_disconnected") from None

    def receive(self, size: int, deadline: float, cancel: Event | None) -> bytearray:
        self._remaining(deadline, cancel)
        data = bytearray(size)
        view = memoryview(data)
        offset = 0
        while offset < size:
            self._remaining(deadline, cancel)
            try:
                # The frame header and chunks of its payload often arrive
                # together. Only wait with the selector if no bytes are ready.
                count = self.channel.recv_into(view[offset:])
            except BlockingIOError:
                remaining = self._remaining(deadline, cancel)
                self.selector.select(min(remaining, _CANCEL_INTERVAL) if cancel else remaining)
                continue
            except OSError:
                raise CaptureFault("worker_disconnected") from None
            if not count:
                raise CaptureFault("incomplete_message" if offset else "worker_disconnected")
            offset += count
        self._remaining(deadline, cancel)
        return data

    def header(self, deadline: float, cancel: Event | None) -> dict:
        size = int.from_bytes(self.receive(4, deadline, cancel), "big")
        if not 0 < size <= _HEADER_LIMIT:
            raise CaptureFault("invalid_message")
        try:
            value = json.loads(self.receive(size, deadline, cancel))
        except (ValueError, RecursionError):
            raise CaptureFault("invalid_message") from None
        if not isinstance(value, dict):
            raise CaptureFault("invalid_message")
        return value

    def close(self, timeout: float, cancel: Event | None = None) -> None:
        """Ask the child to release its capture, then verify it exited."""
        try:
            deadline = time.monotonic() + timeout
            self.request(b"Q", deadline, cancel)
            if self.header(deadline, cancel) != {"kind": "closed"}:
                raise CaptureFault("close_failed")
            self.process.join(self._remaining(deadline, cancel))
            if self.process.exitcode != 0:
                raise CaptureFault("close_failed" if self.process.exitcode is not None else "timeout")
        finally:
            self.abort()

    def abort(self) -> None:
        """Close the channel and synchronously reap this worker, even after timeout."""
        self.selector.close()
        self.channel.close()
        if self.process.pid is not None and self.process.is_alive():
            self.process.terminate()
            self.process.join(_REAP_SECONDS)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(_REAP_SECONDS)
            if self.process.is_alive():
                raise CaptureFault("worker_not_reaped")
        self.process.close()
