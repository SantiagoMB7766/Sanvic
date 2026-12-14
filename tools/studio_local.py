"""Generated-only rehearsal for the optional local Studio worker."""

import base64
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import time

import cv2
import numpy as np

from tools.action_annot_pts import derive, inspect_plan, probe

CLIP = sha256(b"studio-generated-square-25-r1").hexdigest()[:32]
CONTEXT = sha256(b"studio-generated-only-r1").hexdigest()[:32]


@dataclass(frozen=True)
class DrawingGrant:
    """Local rehearsal only. Never a source of authorization for private media."""
    digest: str
    expires: float
    principal: str = "reviewer"
    purpose: str = "generated-square"


def verified_copy(work: Path, grant: DrawingGrant, principal: str) -> Path:
    """Accept only the worker's drawing in its newly allocated POSIX directory."""
    info = work.lstat()
    if (os.name != "posix" or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700 or principal != grant.principal
            or grant.purpose != "generated-square" or not time.monotonic() < grant.expires):
        raise ValueError("Drawing grant denied")
    source = work / "drawing.mp4"
    target = work / "verified.mp4"
    before = source.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid() or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != 0o600 or not 0 < before.st_size <= 64*1024**2):
        raise ValueError("Unsafe drawing")

    def identity(s: os.stat_result) -> tuple:
        return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns

    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if identity(os.fstat(stream.fileno())) != identity(before):
            raise ValueError("Drawing replaced")
        data = stream.read(before.st_size+1)
        if sha256(data).hexdigest() != grant.digest:
            raise ValueError("Drawing digest mismatch")
        with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as out:
            out.write(data)
        stream.seek(0)
        if (stream.read(before.st_size+1) != data or target.read_bytes() != data
                or identity(os.fstat(stream.fileno())) != identity(before)
                or identity(source.lstat()) != identity(before) or not time.monotonic() < grant.expires):
            raise ValueError("Drawing changed or expired")
    return target


def jpeg(image: np.ndarray) -> str:
    ok, data = cv2.imencode(".jpg", image)
    if not ok:
        raise ValueError("JPEG unavailable")
    return base64.b64encode(data).decode("ascii")


def generate(path: Path, count: int = 50) -> str:
    """New moving textured drawing. No media path from the browser."""
    import av

    if not 1 <= count <= 4352:
        raise ValueError("Invalid generated count")
    patch = np.random.default_rng(42).integers(0, 256, (40, 40, 3), dtype=np.uint8)
    unit = Fraction(1, 600)
    with av.open(str(path), "w", options={"video_track_timescale": "600"}) as media:
        track = media.add_stream("mpeg4", rate=25)
        track.cctx.width, track.cctx.height = 180, 320
        track.cctx.time_base = unit
        track.cctx.pix_fmt = "yuv420p"
        track.cctx.bit_rate = 2_000_000
        for i in range(count):
            image = np.full((320, 180, 3), (92, 48, 23), np.uint8)
            y = 200 - 2*min(i % 50, 50-i % 50)
            image[y-40:y, 70:110] = patch
            frame = av.VideoFrame.from_ndarray(image, format="bgr24")
            frame.pts, frame.time_base = i*24, unit
            media.mux(track.encode(frame))
        media.mux(track.encode())
    path.chmod(0o600)
    return sha256(path.read_bytes()).hexdigest()


def prepared(work: Path, count: int = 50):
    """Yield one temporary verified segment at a time; no arbitrary input."""
    source = work / "drawing.mp4"
    original = generate(source, count)
    source = verified_copy(work, DrawingGrant(original, time.monotonic()+60), "reviewer")
    plan = inspect_plan(source)
    if plan["tail"][1] != str(count*40_000_000):
        raise ValueError("Unexpected drawing duration")
    for segment in plan["segments"]:
        with TemporaryDirectory(dir=work) as stage:
            dest = Path(stage) / "part"
            first, size = segment["first"], segment["count"]
            derive(source, dest, first, size)
            path = dest / "clip.mp4"
            mapping = json.loads((dest / "map.json").read_bytes())
            clock = probe(path, upright=True)
            if (mapping["first"] != first or mapping["original"] != original
                    or mapping["sha256"] != sha256(path.read_bytes()).hexdigest()
                    or clock["pts"] != [i*40_000_000 for i in range(size)]
                    or mapping["pts"] != [str(i*40_000_000) for i in range(first, first+size)]
                    or (clock["width"], clock["height"]) != (180, 320)):
                raise ValueError("Drawing map mismatch")
            yield path, mapping


def preview() -> str:
    import av

    with TemporaryDirectory() as work:
        for path, _ in prepared(Path(work)):
            with av.open(str(path)) as media:
                return jpeg(next(media.decode(video=0)).to_ndarray(format="bgr24"))
    raise ValueError("Missing drawing")


def region(value: str) -> tuple[int, int]:
    x, y = map(int, value.split(","))
    if value != f"{x},{y}" or not (12 <= x <= 168 and 24 <= y <= 319):
        raise ValueError("Invalid base")
    return x, y


def closures(output: dict, base: str) -> list:
    """Convert only witnessed closures, never EOF/interruption, to r1."""
    from sanvic.action_events import ActionEvent

    region(base)
    rows = output["rows"]
    if len(rows) != 50 or any(row["index"] != i or row["pts"] != str(i*40_000_000)
                              for i, row in enumerate(rows)):
        raise ValueError("Invalid generated clock")
    events = []
    for row in rows:
        result = row.get("result")
        if not result or not result.get("end_ns"):
            continue
        run = result["run"]
        action = run["action"]
        if result["end_ns"] != row["pts"]:
            raise ValueError("Missing closing observation")
        events.append(ActionEvent(
            schema_version=1, kind="observable_action", action=("lift", "place")[action["label"]],
            clip_id=CLIP, context_id=CONTEXT, block_index=str(result["block_index"]),
            start_ns=action["first"]["timestamp_ns"], confirmation_ns=action["confirmation"]["timestamp_ns"],
            last_admitted_ns=run["last"]["timestamp_ns"], end_ns=row["pts"], duration_ns="2000000000",
            close_reason={"change": "class_change", "uncertain": "observed_background"}[run["reason"]],
            model_sha256=output["model"], profile_sha256=output["profile"],
        ))
    return events


def stream(output: dict):
    yield dict(mode="V4 · inferencia nueva generada · CPU", count=50, step=40)
    yield from output["rows"]
    yield dict(seconds=0, **{k: output[k] for k in ("cpu", "load", "inference", "encoding", "stages")})
