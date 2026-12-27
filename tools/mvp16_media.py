"""Generated-only PyAV child. One segment requested at a time; no media input."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Timer

import numpy as np

PACKET = struct.Struct("!qqq32s")
ACK = struct.Struct("!8sI32s32s")
EOF_MAGIC = b"SVE0F001"
SKIP_MAGIC = b"SVSKIP01"
PROTOCOL = "decoder-eof-r1"
SHAPE = (320, 180, 3)


def map_digest(mapping: dict) -> bytes:
    return sha256(json.dumps(mapping, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).digest()


def valid_receipt(receipt, mapping) -> bool:
    """Structural binding, not authentication against the local OS user."""
    if (not isinstance(mapping, dict) or not isinstance(mapping.get("pts"), list)
            or not isinstance(receipt, dict)
            or set(receipt) != {"protocol", "frames", "map_sha256", "packet_sha256"}):
        return False
    return (receipt["protocol"] == PROTOCOL and type(receipt["frames"]) is int
            and receipt["frames"] == len(mapping["pts"])
            and receipt["map_sha256"] == map_digest(mapping).hex()
            and isinstance(receipt["packet_sha256"], str)
            and len(receipt["packet_sha256"]) == 64
            and all(c in "0123456789abcdef" for c in receipt["packet_sha256"]))


def _read_into(stream, buffer) -> None:
    view = memoryview(buffer).cast("B")
    while view:
        size = stream.readinto(view)
        if type(size) is not int or not 0 < size <= len(view):
            raise ValueError("Truncated decoder packet")
        view = view[size:]


def _read_exact(stream, size: int) -> bytes:
    result = bytearray(size)
    _read_into(stream, result)
    return bytes(result)


def decode(path: Path, mapping: dict):
    import av

    with av.open(str(path)) as clip:
        for i, (frame, pts) in enumerate(zip(clip.decode(video=0), mapping["pts"], strict=True)):
            unit = frame.time_base
            if (frame.is_corrupt or frame.pts is None or not unit or
                    round(frame.pts * unit * 10**9) + int(mapping["pts"][0]) != int(pts)):
                raise ValueError("Invalid clock")
            pixels = np.ascontiguousarray(frame.to_ndarray(format="bgr24"))
            if pixels.shape != SHAPE or pixels.dtype != np.uint8:
                raise ValueError("Unexpected frame")
            yield (frame.pts, unit.numerator, unit.denominator), pixels


def child(count: int) -> None:
    from tools.studio_local import prepared

    if count not in (600, 1500):
        raise ValueError("Generated profiles only")
    out = sys.stdout.buffer
    with TemporaryDirectory() as work:
        for path, mapping in prepared(Path(work), count):
            if "cv2" in sys.modules:
                raise RuntimeError("Decoder isolation violated")
            out.write(json.dumps(mapping).encode() + b"\n")
            out.flush()
            command = sys.stdin.buffer.read(1)
            if command == b"s":
                out.write(ACK.pack(SKIP_MAGIC, 0, map_digest(mapping), sha256().digest()))
                out.flush()
                continue
            if command != b"d":
                return
            packets = sha256()
            consumed = 0
            for clock, image in decode(path, mapping):
                header = PACKET.pack(*clock, sha256(image).digest())
                packets.update(header)
                out.write(header)
                out.write(memoryview(image).cast("B"))
                consumed += 1
            # Only here has zip(strict=True) exhausted the decoder and the
            # PyAV context closed. A producer's final row is not this receipt.
            out.write(ACK.pack(EOF_MAGIC, consumed, map_digest(mapping), packets.digest()))
            out.flush()


class _Frames:
    def __init__(self, process, mapping, terminal):
        self.process, self.mapping, self.terminal = process, mapping, terminal
        self.binding = map_digest(mapping)
        self.started = False
        self.consumed = 0
        self._clocks = []
        self.receipt = None
        self.iterator = self._read()

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.iterator)

    def _read(self):
        self.started = True
        self.process.stdin.write(b"d")
        self.process.stdin.flush()
        packets = sha256()
        for pts in self.mapping["pts"]:
            header = _read_exact(self.process.stdout, PACKET.size)
            tick, num, den, digest = PACKET.unpack(header)
            image = np.empty(SHAPE, np.uint8)
            _read_into(self.process.stdout, image)
            if sha256(image).digest() != digest:
                raise ValueError("Corrupt BGR")
            if min(num, den) <= 0 or tick * num * 10**9 != (
                    int(pts) - int(self.mapping["pts"][0])) * den:
                raise ValueError("Invalid PTS")
            packets.update(header)
            self.consumed += 1
            clock = (tick, num, den)
            self._clocks.append(clock)
            yield clock, image
        marker, count, binding, signature = ACK.unpack(_read_exact(self.process.stdout, ACK.size))
        if (marker != EOF_MAGIC or count != self.consumed or binding != self.binding
                or signature != packets.digest()):
            raise ValueError("Invalid decoder EOF receipt")
        if self.terminal is not None:
            self.terminal()
        self.receipt = dict(protocol=PROTOCOL, frames=count, map_sha256=binding.hex(),
                            packet_sha256=signature.hex())

    def verified_clocks(self) -> list[list[int]]:
        """Copy the exact native ticks and time bases after the EOF proof."""
        if self.receipt is None:
            raise ValueError("Missing decoder EOF")
        return [list(clock) for clock in self._clocks]

    def finish(self):
        """Require worker consumption and exhaust the receipt before any commit."""
        if not self.started or self.consumed != len(self.mapping["pts"]):
            raise ValueError("Incomplete worker consumption")
        if next(self, None) is not None or not valid_receipt(self.receipt, self.mapping):
            raise ValueError("Unverified decoder EOF")
        return dict(self.receipt)


def segments(process: subprocess.Popen, count: int):
    stream = process.stdout
    terminal_checked = False

    def terminal():
        nonlocal terminal_checked
        if not terminal_checked:
            try:
                status = process.wait(timeout=5)
            except subprocess.TimeoutExpired as exc:
                raise ValueError("Decoder did not terminate") from exc
            if status or stream.read(1):
                raise ValueError("Unexpected decoder termination")
            terminal_checked = True

    for first in range(0, count, 256):
        mapping = json.loads(stream.readline(16384))
        if type(mapping["first"]) is not int or mapping["first"] != first or mapping["pts"] != [
                str(i * 40_000_000) for i in range(first, min(first + 256, count))]:
            raise ValueError("Gap or duplicate")
        last = first + len(mapping["pts"]) == count
        frames = _Frames(process, mapping, terminal if last else None)
        yield mapping, frames
        if frames.started:
            frames.finish()
        else:
            marker, skipped, binding, signature = ACK.unpack(_read_exact(stream, ACK.size))
            if (marker != SKIP_MAGIC or skipped or binding != frames.binding
                    or signature != sha256().digest()):
                raise ValueError("Invalid decoder skip receipt")
            if last:
                terminal()
        frames.iterator.close()
    terminal()


@contextmanager
def isolated(count: int, *, timeout: float | None = None):
    """Consume each iterator fully or send 's' before requesting the next map."""
    with TemporaryDirectory() as root:
        import os

        with subprocess.Popen([sys.executable, "-m", "tools.mvp16_media", str(count)],
                              env=dict(os.environ, TMPDIR=root),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            watchdog = Timer(timeout, proc.kill) if timeout is not None else None
            if watchdog:
                watchdog.start()
            try:
                yield proc, segments(proc, count)
            finally:
                if watchdog:
                    watchdog.cancel()
                    watchdog.join()
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


if __name__ == "__main__":
    try:
        child(int(sys.argv[1]))
    except BrokenPipeError:
        # Parent died mid-frame. Context managers have unwound; do not flush again.
        import os
        os._exit(1)
