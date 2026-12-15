"""Generated-only rehearsal for the optional local Studio worker."""

import base64
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
import time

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


def verified_copy(work: Path, grant: DrawingGrant, principal: str, *, drawing: Path | None = None) -> Path:
    """Accept only the worker's drawing in its newly allocated POSIX directory."""
    info = work.lstat()
    if (os.name != "posix" or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700 or principal != grant.principal
            or grant.purpose != "generated-square" or not time.monotonic() < grant.expires):
        raise ValueError("Drawing grant denied")
    source = drawing if drawing is not None else work / "drawing.mp4"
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
    import cv2

    ok, data = cv2.imencode(".jpg", image)
    if not ok:
        raise ValueError("JPEG unavailable")
    return base64.b64encode(data).decode("ascii")


def generate(path: Path, count: int = 50, *, scene: bool = False) -> str:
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
            if scene:
                from tools.studio_scene import tabletop
                image = tabletop(i, patch)
            frame = av.VideoFrame.from_ndarray(image, format="bgr24")
            frame.pts, frame.time_base = i*24, unit
            media.mux(track.encode(frame))
        media.mux(track.encode())
    path.chmod(0o600)
    return sha256(path.read_bytes()).hexdigest()


def prepared(work: Path, count: int = 50, *, digest: str | None = None):
    """Yield one temporary verified segment at a time; no arbitrary input."""
    if digest is None:
        original = generate(work / "drawing.mp4", count)
        source = verified_copy(work, DrawingGrant(original, time.monotonic()+60), "reviewer")
    else:
        source = work / "verified.mp4"
        original = digest
        if source.is_symlink() or sha256(source.read_bytes()).hexdigest() != original:
            raise ValueError("Invalid staged drawing")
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


def model_identity(adapter: Path) -> str:
    return sha256(b"generated-flowbase-cpu-r1" + adapter.read_bytes()
                  + adapter.with_name("head-flowbase_strict.npz").read_bytes()).hexdigest()


@dataclass(frozen=True)
class Drawing:
    original: str
    previews: list[str]
    sources: list[list[str]]
    pictures: list[bytes]

    def verify(self, output: dict, model: str) -> None:
        if (output.get("sources") != self.sources or output.get("model") != model
                or len(output["rows"]) != len(self.pictures)):
            raise ValueError("Incompatible drawing or worker")
        for row, expected in zip(output["rows"], self.pictures, strict=True):
            image = row.get("jpeg")
            if not isinstance(image, str) or sha256(image.encode("ascii")).digest() != expected:
                raise ValueError("Unbound generated frame")


def drawing_catalog(work: Path) -> dict[int, Drawing]:
    """Create the only two MP4s admitted by the visual launcher in this session."""
    import av

    result = {}
    import cv2

    for count in (50, 265):
        pictures, previews, sources = [], [], []
        dest = work / f"dibujo-{count}.mp4"
        if dest.exists() or dest.is_symlink():
            raise ValueError("Nonempty drawing workspace")
        with TemporaryDirectory(dir=work) as stage:
            folder = Path(stage)
            for path, mapping in prepared(folder, count):
                sources.append([mapping["original"], mapping["sha256"]])
                with av.open(str(path)) as media:
                    origin = int(mapping["pts"][0])
                    for i, (frame, pts) in enumerate(zip(media.decode(video=0), mapping["pts"], strict=True)):
                        if origin + round(frame.pts * frame.time_base * 10**9) != int(pts):
                            raise ValueError("Invalid catalog clock")
                        pixels = frame.to_ndarray(format="bgr24")
                        if not i:
                            previews.append(jpeg(pixels))
                        image = jpeg(cv2.copyMakeBorder(pixels, 0, 0, 70, 70, cv2.BORDER_CONSTANT))
                        pictures.append(sha256(image.encode("ascii")).digest())
            (folder / "drawing.mp4").rename(dest)
            result[count] = Drawing(mapping["original"], previews, sources, pictures)
    return result


def region(value: str) -> tuple[int, int]:
    x, y = map(int, value.split(","))
    if value != f"{x},{y}" or not (12 <= x <= 168 and 24 <= y <= 319):
        raise ValueError("Invalid base")
    return x, y


def anchors(value: str) -> list[tuple[int, int]]:
    bases = value.split(";")
    if len(bases) not in (1, 2):
        raise ValueError("Invalid number of anchors")
    return [region(base) for base in bases]


def profile_id(base: str, sources: list | None = None) -> str:
    from tools.action_dino_lab import PROFILE

    points = anchors(base)
    recipe = points[0] if len(points) == 1 else ["drawing-265-r1", *points]
    identity = [asdict(PROFILE), recipe]
    if sources is not None:
        identity.extend(["drawing-source-r1", sources])
    return sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def witnessed(rows: list, count: int = 50) -> None:
    """Rebuild the producer from observed scores, without trusting worker references."""
    from tools import action_dino_lab as lab

    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Invalid generated count")
    gate = lab.ActionProducer(lab.PROFILE, count * 40_000_000)
    history = block = 0
    lost = False
    for i, row in enumerate(rows):
        ns = i * 40_000_000
        if (not isinstance(row, dict) or type(row.get("index")) is not int or row["index"] != i
                or row.get("pts") != str(ns) or type(row.get("block")) is not int or row["block"] != block
                or row.get("boundary") != (None if i else "start") or "interrupted" in row
                or ("eof" in row) != (i == count-1)):
            raise ValueError("Invalid generated clock or block")
        history += 1
        lost |= row.get("decision") == "absent"
        decision = "absent" if lost else "warmup"
        result = None
        if not lost and history >= lab.WINDOW:
            p = row.get("scores")
            if (not isinstance(p, list) or len(p) != 3 or any(type(v) not in (int, float)
                    or not 0 <= v <= 1 for v in p) or abs(sum(p)-1) > 1e-10):
                raise ValueError("Invalid scores")
            second, first = sorted(p)[-2:]
            decision = "ambiguous"
            if first >= lab.PROFILE.min_score and first-second >= lab.PROFILE.min_margin:
                decision = ("lift", "place", "background")[p.index(first)]
                ref = lab.ObservationRef("generated-v4", ns, i)
                result = gate.update(ref, None if decision == "background" else tuple(p[:2]),
                                     previous_cell=lab.Interval(ns-40_000_000, ns))
        elif "scores" in row:
            raise ValueError("Unexpected scores")
        if decision in ("absent", "ambiguous"):
            result = gate.interrupt(decision)
            history = 0
            block += 1
        # Canonical JSON distinguishes false, 0.0 and 0, including nested labels.
        if (decision != row.get("decision") or json.dumps(row.get("result"), sort_keys=True)
                != json.dumps(lab._record(result), sort_keys=True)):
            raise ValueError("Unwitnessed action")
    if json.dumps(rows[-1]["eof"], sort_keys=True) != json.dumps(lab._record(gate.finish()), sort_keys=True):
        raise ValueError("Invalid terminal observation")


def timeline(output: dict, base: str) -> list:
    """Validate local clocks first. Translate only copies, never join producer state."""
    from copy import deepcopy

    rows = output["rows"]
    if len(anchors(base)) == 1:
        witnessed(rows)
        return rows
    if not isinstance(rows, list) or len(rows) != 265:
        raise ValueError("Incomplete drawing")
    witnessed(rows[:256], 256)
    witnessed(rows[256:], 9)
    translated = deepcopy(rows[256:])
    block = rows[255]["block"] + 1
    for row in translated:
        row["block"] += block
        row["index"] += 256
        row["pts"] = str(int(row["pts"]) + 10_240_000_000)
        for result in (row.get("result"), row.get("eof")):
            if not result:
                continue
            result["block_index"] += block
            if result["end_ns"]:
                result["end_ns"] = row["pts"]
            run = result["run"]
            for ref in (run["action"]["first"], run["action"]["confirmation"], run["last"]):
                ref["frame_index"] += 256
                ref["timestamp_ns"] = str(int(ref["timestamp_ns"]) + 10_240_000_000)
    translated[0]["boundary"] = "reset"
    return rows[:256] + translated


LONG_CLIP = sha256(b"studio-generated-square-265-r1").hexdigest()[:32]


def closures(output: dict, base: str) -> list:
    """Convert only witnessed closures, never EOF/interruption, to r1."""
    from sanvic.action_events import ActionEvent

    if (not isinstance(output, dict) or output.get("profile") != profile_id(base, output.get("sources"))
            or not isinstance(output.get("model"), str) or not re.fullmatch("[0-9a-f]{64}", output["model"])
            or "rows" not in output):
        raise ValueError("Unbound region or profile")
    rows = timeline(output, base)
    events = []
    for row in rows:
        result = row.get("result")
        if not result or not result.get("end_ns"):
            continue
        run = result["run"]
        action = run["action"]
        if type(action["label"]) is not int or action["label"] not in (0, 1) or result["end_ns"] != row["pts"]:
            raise ValueError("Missing closing observation")
        events.append(ActionEvent(
            schema_version=1, kind="observable_action", action=("lift", "place")[action["label"]],
            clip_id=CLIP if len(rows) == 50 else LONG_CLIP, context_id=CONTEXT, block_index=str(result["block_index"]),
            start_ns=action["first"]["timestamp_ns"], confirmation_ns=action["confirmation"]["timestamp_ns"],
            last_admitted_ns=run["last"]["timestamp_ns"], end_ns=row["pts"], duration_ns=str(len(rows)*40_000_000),
            close_reason={"change": "class_change", "uncertain": "observed_background"}[run["reason"]],
            model_sha256=output["model"], profile_sha256=output["profile"],
        ))
    return events


def validated(output: dict, base: str, *, extended: bool) -> list:
    events = closures(output, base)
    if not isinstance(output.get("stages"), dict) or any(
        type(v) not in (int, float) or not 0 <= v < float("inf") for v in (
            *(output.get(k) for k in ("load", "cpu", "encoding", "inference")), *output["stages"].values()
        )
    ):
        raise ValueError("Invalid resource measurements")
    if extended:
        sources = output.get("sources")
        if (not isinstance(sources, list) or len(sources) != len(anchors(base))
                or any(not isinstance(pair, list) or len(pair) != 2 or any(
                    not isinstance(s, str) or not re.fullmatch("[a-f0-9]{64}", s) for s in pair
                ) or pair[0] != sources[0][0] for pair in sources)):
            raise ValueError("Invalid drawing provenance")
    for row in output["rows"]:
        if (row.get("boxes") != [] or not isinstance(row.get("jpeg"), str) or not row["jpeg"]
                or len(json.dumps(row, ensure_ascii=True, allow_nan=False)) > 200000):
            raise ValueError("Invalid frame")
    return events


def stream(output: dict, base: str):
    rows = timeline(output, base)
    yield dict(mode="V4 · inferencia nueva generada · CPU", count=len(rows), step=40)
    yield from rows
    yield dict(seconds=0, **{k: output[k] for k in ("cpu", "load", "inference", "encoding", "stages")})
