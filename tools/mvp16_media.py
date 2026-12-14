"""Generated-only PyAV child. One segment requested at a time; no media input."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

PACKET = struct.Struct("!qqq32s")
SHAPE = (320, 180, 3)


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
                continue
            if command != b"d":
                return
            for clock, image in decode(path, mapping):
                out.write(PACKET.pack(*clock, sha256(image).digest()))
                out.write(memoryview(image).cast("B"))
            out.flush()


def segments(process: subprocess.Popen, count: int):
    stream = process.stdout

    def frames(mapping):
        process.stdin.write(b"d")
        process.stdin.flush()
        for pts in mapping["pts"]:
            tick, num, den, digest = PACKET.unpack(stream.read(PACKET.size))
            image = np.empty(SHAPE, np.uint8)
            if stream.readinto(image) != image.nbytes or sha256(image).digest() != digest:
                raise ValueError("Truncated or corrupt BGR")
            if tick * num * 10**9 != (int(pts) - int(mapping["pts"][0])) * den or min(num, den) <= 0:
                raise ValueError("Invalid PTS")
            yield (tick, num, den), image

    for first in range(0, count, 256):
        mapping = json.loads(stream.readline(16384))
        if mapping["first"] != first or mapping["pts"] != [
                str(i * 40_000_000) for i in range(first, min(first + 256, count))]:
            raise ValueError("Gap or duplicate")
        yield mapping, frames(mapping)
    if stream.read(1) or process.wait(timeout=5):
        raise ValueError("Unexpected decoder termination")


@contextmanager
def isolated(count: int):
    """Consume each iterator fully or send 's' before requesting the next map."""
    with TemporaryDirectory() as root:
        import os

        with subprocess.Popen([sys.executable, "-m", "tools.mvp16_media", str(count)],
                              env=dict(os.environ, TMPDIR=root),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                yield proc, segments(proc, count)
            finally:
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
