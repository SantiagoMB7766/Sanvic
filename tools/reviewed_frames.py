"""Produce a private PNG sequence from a separately authorized, reviewed plan.

The custodian must supply the original identity, native timeline, independent
per-crop pixel commitments and a live scope check. This tool cannot determine
who is covered in an image, or authorize inspection, derivation or inference.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import BinaryIO

import numpy as np

from sanvic.offline_reviewed_crop import ReviewedCrop
from sanvic.offline_video_orientation import orient_bgr, rotation_ccw
from tools.action_annot_pts import OPTIONS, _display_matrix, plan_segments


_DIGEST = re.compile("[0-9a-f]{64}")
_MAX_SOURCE = 128 * 1024**2
_MAX_PIXELS = 128_000_000
_AV = "19.1.0"


def _check(ok: bool) -> None:
    if not ok:
        raise ValueError("Incomplete or inconsistent reviewed selection")


@dataclass(frozen=True)
class Selection:
    """One explicit frame; no inheritance of an earlier spatial review."""

    index: int
    crop: ReviewedCrop
    bgr_sha256: str


@dataclass(frozen=True)
class Plan:
    original_sha256: str
    width: int
    height: int
    matrix: tuple[int, ...] | None
    unit: Fraction
    ticks: tuple[int, ...]
    end_tick: int
    selected: tuple[Selection, ...]

    def __post_init__(self) -> None:
        _check(type(self.original_sha256) is str and bool(_DIGEST.fullmatch(self.original_sha256)))
        w, h = self.width, self.height
        _check(type(w) is int and type(h) is int and 16 <= min(w, h)
               and max(w, h) <= 3840 and w*h <= 3840*2160)
        if self.matrix is not None and abs(rotation_ccw(self.matrix, w, h)) == 90:
            w, h = h, w
        _check(type(self.unit) is Fraction and self.unit > 0
               and max(self.unit.numerator, self.unit.denominator) < 2**31
               and type(self.ticks) is tuple and 1 <= len(self.ticks) <= 4352
               and all(type(t) is int and 0 <= t < 2**63 for t in (*self.ticks, self.end_tick)))
        plan_segments(list(self.ticks), self.unit, self.end_tick)
        _check(type(self.selected) is tuple and 1 <= len(self.selected) <= 256)
        last, pixels = -1, 0
        for s in self.selected:
            _check(type(s) is Selection and type(s.index) is int and last < s.index < len(self.ticks)
                   and type(s.crop) is ReviewedCrop
                   and (s.crop.source_width, s.crop.source_height) == (w, h)
                   and type(s.bgr_sha256) is str and bool(_DIGEST.fullmatch(s.bgr_sha256)))
            pixels += s.crop.width * s.crop.height
            last = s.index
        _check(pixels <= _MAX_PIXELS)

    def digest(self) -> str:
        """Bind even omitted positions. Pin this value outside the export."""
        return sha256(_json({**asdict(self), "unit": str(self.unit)})).hexdigest()


def _json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _decode() -> None:
    """Private pipe worker. Only PyAV imports FFmpeg in this process."""
    import av
    from io import BytesIO

    _check(av.__version__ == _AV)
    pin, indices = json.loads(sys.stdin.buffer.readline(4096))
    data = sys.stdin.buffer.read(_MAX_SOURCE + 1)
    _check(0 < len(data) <= _MAX_SOURCE and sha256(data).hexdigest() == pin)
    selected = set(indices)
    out = sys.stdout.buffer
    with av.open(BytesIO(data), options=OPTIONS) as media:
        track, = media.streams.video
        w, h = track.cctx.width, track.cctx.height
        _check(16 <= min(w, h) and max(w, h) <= 3840 and w*h <= 3840*2160
               and 0 <= track.frames <= 4352)
        track.cctx.thread_count = 1
        count = 0
        for i, frame in enumerate(media.decode(video=0)):
            _check(i < 4352 and (frame.width, frame.height) == (w, h) and not frame.is_corrupt
                   and type(frame.pts) is int and frame.time_base == track.time_base)
            matrix = _display_matrix(frame)
            if matrix is not None:
                _check((frame.rotation - rotation_ccw(matrix, w, h)) % 360 == 0)
            out.write(_json([w, h, matrix, str(frame.time_base), frame.pts]) + b"\n")
            if i in selected:
                pixels = frame.to_ndarray(format="bgr24")
                _check(pixels.shape == (h, w, 3) and pixels.dtype == np.uint8)
                out.write(pixels.tobytes())
            count += 1
        _check(count > 0 and track.frames in (0, count) and type(frame.duration) is int
               and frame.duration > 0)
        end = frame.pts + frame.duration
    out.write(_json(["end", end]) + b"\n")


@contextmanager
def _reader(source: Path, plan: Plan) -> Iterator[BinaryIO]:
    _check(source.is_file() and not source.is_symlink() and source.stat().st_size <= _MAX_SOURCE)
    args = [sys.executable, "-m", "tools.reviewed_frames"]
    with source.open("rb") as src, subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as worker:
        try:
            assert worker.stdin is not None and worker.stdout is not None
            worker.stdin.write(_json([plan.original_sha256, [s.index for s in plan.selected]]) + b"\n")
            remaining = _MAX_SOURCE + 1
            while remaining and (chunk := src.read(min(remaining, 1024**2))):
                worker.stdin.write(chunk)
                remaining -= len(chunk)
            worker.stdin.close()
            yield worker.stdout
            _check(worker.wait(timeout=10) == 0)
        finally:
            if worker.poll() is None:
                worker.kill()


def _produce(stream: BinaryIO, plan: Plan, stage: Path, guard: Callable[[], None]) -> bytes:
    import cv2

    selected = {s.index: s for s in plan.selected}
    rows = []
    for i, tick in enumerate(plan.ticks):
        guard()
        header = [plan.width, plan.height, plan.matrix, str(plan.unit), tick]
        _check(stream.readline(512) == _json(header) + b"\n")
        if i not in selected:
            continue
        s = selected[i]
        raw = stream.read(plan.width * plan.height * 3)
        frame = np.frombuffer(raw, np.uint8).reshape(plan.height, plan.width, 3)
        if plan.matrix is not None:
            frame = orient_bgr(frame, plan.matrix)
        crop = s.crop.extract(frame)
        _check(sha256(crop).hexdigest() == s.bgr_sha256)
        ok, png = cv2.imencode(".png", crop)
        _check(ok)
        guard()
        name = f"frame-{i:04d}.png"
        with (stage/name).open("xb") as file:
            file.write(png)
        rows.append(dict(index=i, pts=tick, ns=round(tick*plan.unit*10**9),
                         crop=asdict(s.crop), bgr_sha256=s.bgr_sha256,
                         file=name, png_sha256=sha256(png).hexdigest()))
    _check(stream.readline(512) == _json(["end", plan.end_tick]) + b"\n"
           and not stream.read(1))
    guard()
    return _json(dict(recipe="reviewed-png-v1", original_sha256=plan.original_sha256,
                      plan_sha256=plan.digest(), width=plan.width, height=plan.height,
                      matrix=plan.matrix, time_base=str(plan.unit), end_tick=plan.end_tick,
                      source_count=len(plan.ticks), pyav=_AV, opencv=cv2.__version__, rows=rows))


def verify(folder: Path, plan: Plan, receipt_sha256: str) -> None:
    """Reread the complete derivative against external plan and receipt pins."""
    import cv2

    _check(type(plan) is Plan and not folder.is_symlink())
    paths = list(folder.iterdir())
    _check(len(paths) == len(plan.selected)+1 and all(
        not p.is_symlink() and p.is_file() and p.stat().st_nlink == 1 for p in paths))
    receipt = folder/"receipt.json"
    _check(receipt.stat().st_size <= 1024**2)
    raw = receipt.read_bytes()
    _check(sha256(raw).hexdigest() == receipt_sha256)
    d = json.loads(raw)
    _check(d["plan_sha256"] == plan.digest() and d["original_sha256"] == plan.original_sha256)
    for row, s in zip(d["rows"], plan.selected, strict=True):
        name = f"frame-{s.index:04d}.png"
        tick = plan.ticks[s.index]
        _check(row["file"] == name and row["index"] == s.index
               and row["pts"] == tick and row["ns"] == round(tick*plan.unit*10**9)
               and row["crop"] == asdict(s.crop) and row["bgr_sha256"] == s.bgr_sha256)
        path = folder/name
        _check(path.stat().st_size <= 32*1024**2)
        png = path.read_bytes()
        _check(sha256(png).hexdigest() == row["png_sha256"])
        frame = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        _check(frame is not None and frame.shape == (s.crop.height, s.crop.width, 3)
               and sha256(frame).hexdigest() == s.bgr_sha256)


def derive(source: Path, dest: Path, plan: Plan, current: Callable[[str], bool]) -> str:
    """Use a custodian-owned, exclusive private workspace and regular local files."""
    _check(type(plan) is Plan)
    pin = plan.digest()

    def guard() -> None:
        if current(pin) is not True:
            raise PermissionError("No current scope for this exact plan")

    guard()
    _check(not source.anchor.startswith("\\\\") and not dest.anchor.startswith("\\\\")
           and not dest.exists() and not dest.is_symlink()
           and not any((p/".git").exists() for p in dest.resolve().parents))
    with TemporaryDirectory(prefix=".review-", dir=dest.parent) as tmp:
        stage = Path(tmp)
        with _reader(source, plan) as stream:
            receipt = _produce(stream, plan, stage, guard)
        (stage/"receipt.json").write_bytes(receipt)
        digest = sha256(receipt).hexdigest()
        guard()
        verify(stage, plan, digest)
        guard()
        _check(not dest.exists() and not dest.is_symlink())
        stage.rename(dest)
        return digest


if __name__ == "__main__":
    _decode()
