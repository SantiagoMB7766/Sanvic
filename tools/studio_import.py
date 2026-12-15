"""One-shot preparation of server-generated drawings. Optional local neural sampling, no user media."""

from contextlib import closing
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys
from time import monotonic, sleep, time
from typing import Callable

from tools import studio_local

COUNTS = (600, 1500)
STEP_NS = 40_000_000


@dataclass(frozen=True)
class ClockScope:
    """Expected binding from the trusted custodian. Not a grant or an upload DTO."""

    principal: str
    job: str
    attempt: str
    digest: str
    size: int
    expires: float
    deadline: float


def clock_guard(scope: ClockScope, payload: bytes, *,
                current: Callable[[], ClockScope | None]) -> Callable[[str], bool]:
    """Inactive local-file preflight for an isolated clock inspector, never inference.

    `current` must resolve a live, single-purpose authorization for the authenticated
    owner and attempt outside this module. No source path, opener or default provider.
    """
    import math
    import re

    if (type(scope) is not ClockScope or type(payload) is not bytes
            or type(scope.size) is not int or not 0 < scope.size == len(payload) <= 64*1024**2
            or any(type(x) is not str or not x for x in (scope.principal, scope.job, scope.attempt))
            or type(scope.digest) is not str or not re.fullmatch("[a-f0-9]{64}", scope.digest)
            or any(type(t) not in (float, int) or not math.isfinite(t)
                   for t in (scope.expires, scope.deadline))):
        raise ValueError("Invalid clock scope")

    denied = False

    def permitted(digest: str) -> bool:
        nonlocal denied
        if denied:
            return False
        # A failed lookup or withdrawal cannot be undone by a later stale positive.
        denied = True
        live = current()
        if (type(digest) is str and digest == scope.digest and type(live) is ClockScope
                and live == scope and type(live.size) is int
                and 0 < scope.expires-time() <= 300 and 0 < scope.deadline-monotonic() <= 300):
            denied = False
        return not denied

    if (not permitted(scope.digest) or sha256(payload).hexdigest() != scope.digest
            or not permitted(scope.digest)):
        raise PermissionError("Clock scope unavailable")
    return permitted


def identity(path: Path) -> tuple:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError("Invalid generated source")
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns, info.st_size


@dataclass(frozen=True)
class Example:
    count: int
    path: Path
    digest: str
    stamp: tuple
    scene: bool = False

    def summary(self) -> dict:
        return dict(count=self.count, bytes=self.stamp[-1], digest=self.digest,
                    segments=(self.count+255)//256, seconds=self.count//25)

    def verify(self) -> None:
        if identity(self.path) != self.stamp:
            raise ValueError("Generated source changed")

    def stage(self, work: Path, grant: studio_local.DrawingGrant, principal: str) -> None:
        self.verify()
        if grant.digest != self.digest:
            raise ValueError("Wrong drawing")
        studio_local.verified_copy(work, grant, principal, drawing=self.path)
        self.verify()


def catalog(work: Path, *, tabletop: bool = False) -> dict[str, Example]:
    """The launcher owns this directory. No path is accepted from a client."""
    info = work.lstat()
    if (os.name != "posix" or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("Private workspace required")
    result = {}
    for count in COUNTS:
        path = work / f"ensayo-{count}.mp4"
        if path.exists() or path.is_symlink():
            raise ValueError("Nonempty workspace")
        digest = studio_local.generate(path, count)
        result[digest] = Example(count, path, digest, identity(path))
    if tabletop:
        path = work / "tabletop.mp4"
        if path.exists() or path.is_symlink():
            raise ValueError("Nonempty workspace")
        digest = studio_local.generate(path, 600, scene=True)
        result[digest] = Example(600, path, digest, identity(path), True)
    return result


def sampler(weights: Path, script: Path | None = None, identity: str | None = None,
            *, progress: Path | None = None, camera: bool = False):
    """Reuse a single offline CPU model. Each generated segment starts a new window."""
    import av
    import numpy as np
    from tools.dinov2_lab import DinoV2Embedding

    if (camera and not progress) or (progress and not script):
        raise ValueError("Full analysis requires V4")
    if script:
        if script.name != "visual_adapter.py" or studio_local.model_identity(script) != identity:
            raise ValueError("Adapter changed")
        sys.path.insert(0, str(script.parent))
        import visual_adapter as adapter
        if not script.samefile(adapter.__file__):
            raise ValueError("Wrong adapter")
        params = adapter.weights()
    loading = monotonic()
    model = DinoV2Embedding(weights, letterbox=True)
    loaded = monotonic()
    previous_capture = None

    def sample(path, mapping):
        size = len(mapping["pts"]) if progress else min(25, len(mapping["pts"]))
        first = mapping["first"]
        consumed = 0
        decode = latency = 0.
        pictures = []

        def frames():
            nonlocal consumed, decode, latency, previous_capture
            with av.open(str(path)) as media:
                before = monotonic()
                decoder = media.decode(video=0)
                for i, frame in enumerate(decoder):
                    if frame.pts is None or frame.time_base is None:
                        raise ValueError("Missing sample time")
                    local = round(frame.pts * frame.time_base * 10**9)
                    if local != i * STEP_NS or int(mapping["pts"][i]) != first * STEP_NS + local:
                        raise ValueError("Invalid sample time")
                    image = frame.to_ndarray(format="bgr24")
                    if image.dtype != np.uint8 or image.shape != (320, 180, 3):
                        raise ValueError("Invalid sample pixels")
                    pixels = np.ascontiguousarray(image)
                    decode += monotonic()-before
                    captured = monotonic()
                    if camera:
                        # Space actual captures across segments. Never catch up or change PTS.
                        if previous_capture is not None:
                            deadline = previous_capture + STEP_NS/1e9
                            while captured < deadline:
                                sleep(deadline - captured)
                                captured = monotonic()
                        previous_capture = captured
                    if progress:
                        encoding = monotonic()
                        pictures.append(studio_local.jpeg(pixels))
                        times["encoding"] += monotonic()-encoding
                    consumed += 1
                    yield i, local, pixels, "covered" if i else "start"
                    latency += monotonic()-captured
                    if progress and (consumed % 5 == 0 or consumed == size):
                        tmp = progress.with_suffix(".tmp")
                        tmp.write_text(json.dumps(dict(processed=first+consumed, first=first,
                            image=pictures[-1], seconds=monotonic()-loaded, latencyMs=1000*latency/consumed)))
                        tmp.replace(progress)
                    if i + 1 == size:
                        if progress and next(decoder, None) is not None:
                            raise ValueError("Unexpected trailing frame")
                        return
                    before = monotonic()
                raise ValueError("Incomplete decode")

        if script:
            y = 200 if camera else 200 - 2*min(first % 50, 50-first % 50)
            times = dict(flow=0., head=0., neural=0., encoding=0.)
            with closing(frames()) as source:
                rows = adapter.infer(model, params, source, (90, y), size * STEP_NS, times)
                if progress and consumed == size:
                    next(source, None)  # verify EOF even for fixed-count consumers
            if consumed != size or len(rows) != size + 1 or studio_local.model_identity(script) != identity:
                raise ValueError("Invalid sample")
            rows[-2].update(rows.pop())
            studio_local.witnessed(rows, size)
            if progress:
                if len(pictures) != size:
                    raise ValueError("Incomplete evidence")
                events = []
                for i, row in enumerate(rows):
                    result = row.get("result")
                    if result and result.get("end_ns"):
                        action = result["run"]["action"]
                        index = int(action["confirmation"]["timestamp_ns"]) // STEP_NS
                        trail = [r["track"]["box"] for r in rows[max(0, index-12):index+1]]
                        events.append(dict(action=("lift", "place")[action["label"]], trail=trail,
                                           frame=first+index, end=first+i, image=pictures[index],
                                           track=rows[index]["track"]["box"]))
                return dict(mode="camera" if camera else "full", frames=size, events=events,
                            decisions=Counter(r["decision"] for r in rows),
                            scored=sum("scores" in row for row in rows), stages=times,
                            decode=decode, load=loaded-loading, latencyMs=1000*latency/size,
                            terminal=bool(rows[-1]["eof"]))
            return dict(mode="V4", frames=size, scored=sum("scores" in row for row in rows))
        with closing(frames()) as source:
            vectors = [model.extract(frame) for _, _, frame, _ in source]
        if len(vectors) != size:
            raise ValueError("Incomplete sample")
        delta = max(float(np.linalg.norm(a-b)) for a, b in zip(vectors, vectors[1:]))
        return dict(mode="DINOv2", frames=size, maxChange=delta)

    return sample


def inspect(work: Path, count: int, digest: str, sample=None) -> dict:
    """One bounded derivative at a time. Return clock metadata, never pixels."""
    if count not in COUNTS:
        raise ValueError("Unknown drawing")
    start = monotonic()
    segments = []
    position = 0
    peak = 0
    for path, mapping in studio_local.prepared(work, count, digest=digest):
        size = len(mapping["pts"])
        if (mapping["first"] != position or not 1 <= size <= 256
                or int(mapping["duration"]) != (position + size) * STEP_NS):
            raise ValueError("Invalid segment")
        peak = max(peak, path.stat().st_size)
        segments.append(dict(first=position, count=size, start=mapping["pts"][0], last=mapping["pts"][-1]))
        if sample:
            segments[-1]["sample"] = sample(path, mapping)
        position += size
    if position != count or len(segments) != (count+255)//256:
        raise ValueError("Incomplete timeline")
    staged = work / "verified.mp4"
    if staged.is_symlink() or sha256(staged.read_bytes()).hexdigest() != digest:
        raise ValueError("Staged copy changed")
    return dict(count=count, segments=segments, peakBytes=peak, seconds=monotonic()-start,
                excludedNs=str(len(segments)*STEP_NS))


if __name__ == "__main__":
    options = [Path(sys.argv[5]), sys.argv[6]] if len(sys.argv) >= 7 else []
    progress = Path(sys.argv[1]) / "pulse.json" if len(sys.argv) == 8 else None
    sample = sampler(Path(sys.argv[4]), *options, progress=progress,
                     camera=sys.argv[-1] == "camera") if len(sys.argv) > 4 else None
    print(json.dumps(inspect(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sample), allow_nan=False))
