"""One-shot preparation of server-generated drawings. Optional local neural sampling, no user media."""

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys
from time import monotonic

from tools import studio_local

COUNTS = (600, 1500)
STEP_NS = 40_000_000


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


def catalog(work: Path) -> dict[str, Example]:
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
    return result


def sampler(weights: Path, script: Path | None = None, identity: str | None = None):
    """Reuse a single offline CPU model. Each generated segment starts a new window."""
    import av
    import numpy as np
    from tools.dinov2_lab import DinoV2Embedding

    if script:
        if script.name != "visual_adapter.py" or studio_local.model_identity(script) != identity:
            raise ValueError("Adapter changed")
        sys.path.insert(0, str(script.parent))
        import visual_adapter as adapter
        if not script.samefile(adapter.__file__):
            raise ValueError("Wrong adapter")
        params = adapter.weights()
    model = DinoV2Embedding(weights, letterbox=True)

    def sample(path, mapping):
        size = min(25, len(mapping["pts"]))
        first = mapping["first"]
        consumed = 0

        def frames():
            nonlocal consumed
            with av.open(str(path)) as media:
                for i, frame in enumerate(media.decode(video=0)):
                    if frame.pts is None or frame.time_base is None:
                        raise ValueError("Missing sample time")
                    local = round(frame.pts * frame.time_base * 10**9)
                    if local != i * STEP_NS or int(mapping["pts"][i]) != first * STEP_NS + local:
                        raise ValueError("Invalid sample time")
                    image = frame.to_ndarray(format="bgr24")
                    if image.dtype != np.uint8 or image.shape != (320, 180, 3):
                        raise ValueError("Invalid sample pixels")
                    pixels = np.ascontiguousarray(image)
                    consumed += 1
                    yield i, local, pixels, "covered" if i else "start"
                    if i + 1 == size:
                        return
                raise ValueError("Incomplete decode")

        if script:
            y = 200 - 2*min(first % 50, 50-first % 50)
            times = dict(flow=0., head=0., neural=0., encoding=0.)
            with closing(frames()) as source:
                rows = adapter.infer(model, params, source, (90, y), size * STEP_NS, times)
            if consumed != size or len(rows) != size + 1 or studio_local.model_identity(script) != identity:
                raise ValueError("Invalid sample")
            rows[-2].update(rows.pop())
            studio_local.witnessed(rows, size)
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
    options = [Path(sys.argv[5]), sys.argv[6]] if len(sys.argv) == 7 else []
    sample = sampler(Path(sys.argv[4]), *options) if len(sys.argv) > 4 else None
    print(json.dumps(inspect(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sample), allow_nan=False))
