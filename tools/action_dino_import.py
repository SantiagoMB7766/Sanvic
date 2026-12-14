"""Prepare local, approved video clips for tools.action_dino_lab."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from sanvic.extract_frames import snapshot
from tools.action_dino_lab import PROFILE, TARGETS, _fields, _ns, _unique, inspect_clips
from tools.physical_video_source import PhysicalVideoSource


def container_clock(path: Path, *, upright: bool = False) -> dict:
    # Keep PyAV and OpenCV's bundled FFmpeg in separate processes.
    command = [sys.executable, "-I", str(Path(__file__).with_name("action_annot_pts.py"))]
    if upright:
        command.append("--upright")
    result = subprocess.run([*command, str(path)], capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise ValueError(f"{path.name}: {result.stderr.strip() or 'fallo al leer PTS'}")
    return json.loads(result.stdout)


def mapped_timeline(row: dict) -> tuple[list[int], int, int]:
    data = row["map"]
    _fields(data, "original sha256 first pts duration")
    if (not isinstance(data["original"], str) or not re.fullmatch("[a-f0-9]{64}", data["original"])
            or data["sha256"] != row["sha256"] or type(data["first"]) is not int
            or not isinstance(data["pts"], list) or not 1 <= len(data["pts"]) <= 256
            or not 0 <= data["first"] <= 2**63-len(data["pts"])):
        raise ValueError(f"{row['clip']}: identidad o índice de mapa inválido")
    pts = [_ns(t) for t in data["pts"]]
    duration = _ns(data["duration"])
    if duration <= pts[-1] or any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError(f"{row['clip']}: mapa PTS incompatible")
    return pts, data["first"], duration


def check_segment_lineage(rows: list[dict]) -> None:
    digests = Counter(row["sha256"] for row in rows)
    by_original = {}
    for row in rows:
        if "map" not in row:
            continue
        pts, first, duration = mapped_timeline(row)
        original = row["map"]["original"]
        if original in digests or digests[row["sha256"]] != 1:
            raise ValueError(f"{row['clip']}: original o derivado duplicado")
        owner = (row["session"], row["group"], row["split"])
        expected, segments = by_original.setdefault(original, (owner, []))
        if owner != expected:
            raise ValueError(f"{row['clip']}: original con sesión, grupo o partición distintos")
        segments.append((first, first + len(pts), pts[0], duration))
    for _, segments in by_original.values():
        segments.sort()
        for previous, current in zip(segments, segments[1:]):
            if previous[1] > current[0] or previous[3] > current[2]:
                raise ValueError("Segmentos del mismo original solapados o fuera de orden")


def _plan(row: dict, root: Path) -> tuple[dict, PhysicalVideoSource]:
    keys = "clip session group split permit duration frames video sha256 height width"
    _fields(row, keys + (" map" if isinstance(row, dict) and "map" in row else ""))
    if not isinstance(row["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", row["sha256"]):
        raise ValueError("Invalid video SHA-256")
    clip = {key: row[key] for key in ("clip", "session", "group", "split", "permit", "duration")}
    frames = clip["frames"] = []
    items = row["frames"]
    if not isinstance(items, list) or not 1 <= len(items) <= 256:
        raise ValueError("Expected 1..256 observations")
    times = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Expected frame object")
        status = item.get("status", "ok")
        keys = "index pts"
        if "status" in item:
            keys += " status"
        if "edge" in item:
            keys += " edge"
        if status == "ok" and row["split"] != "test":
            keys += " target"
        _fields(item, keys)
        if type(item["index"]) is not int:
            raise ValueError("Expected integer source index")
        pts = _ns(item["pts"])
        edge = item.get("edge", "uncovered" if frames else "start")
        if frames and edge == "covered":
            # A claim of support cannot bridge an omission or an invalid read.
            previous = frames[-1]
            if (previous["status"] != "ok" or status != "ok"
                    or item["index"] != previous["index"] + 1
                    or pts - times[-1] > PROFILE.max_gap_ns):
                edge = "uncovered"
        times.append(pts)
        frame = dict(item, edge=edge, status=status)
        if status == "ok":
            frame.update(width=row["width"], height=row["height"])
        frames.append(frame)
    if "map" in row:
        mapped, first, duration = mapped_timeline(row)
        if (mapped != times or duration != _ns(row["duration"])
                or any(f["index"] != first + i for i, f in enumerate(frames))):
            raise ValueError(f"{row['clip']}: filas incompatibles con mapa PTS")
    name = row["video"]
    if not isinstance(name, str) or Path(name).name != name or ":" in name or "\\" in name:
        raise ValueError("Expected local video basename")
    path = root / name
    if path.is_symlink() or path.suffix.lower() not in (".avi", ".mov", ".mp4", ".mkv"):
        raise ValueError("Expected local video file")
    # OpenCV reports playback relative to the first sample. Never export that clock.
    schedule = tuple(t - times[0] for t in times)
    return clip, PhysicalVideoSource(path, schedule, (row["height"], row["width"], 3))


def import_clips(manifest: Path, output: Path) -> None:
    """Publish a new private directory only after complete decoding and validation."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with manifest.open("rb") as stream:
        data = stream.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError("Manifest exceeds budget")
    rows = json.loads(data, object_pairs_hook=_unique)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise ValueError("Expected 1..64 clips")
    root = manifest.resolve().parent
    plans = [_plan(row, root) for row in rows]
    clips = [clip for clip, _ in plans]
    support, blind = inspect_clips(clips, before_decode=True)
    check_segment_lineage(rows)
    owners = {}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        for row, (clip, source) in zip(rows, plans, strict=True):
            path = root / row["video"]
            if not path.is_file():
                raise ValueError(f"Missing video: clip {clip['clip']}")
            before = snapshot(path) if "map" in row else None
            with path.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            if digest != row["sha256"]:
                raise ValueError(f"Video mismatch: clip {clip['clip']}")
            if owners.setdefault(digest, clip["split"]) != clip["split"]:
                raise ValueError("Split leakage")
            if before is not None:
                clock = container_clock(path, upright=True)
                pts, _, _ = mapped_timeline(row)
                actual = clock["pts"]
                if ([t-pts[0] for t in pts] != [t-actual[0] for t in actual]
                        or (clock["height"], clock["width"]) != (row["height"], row["width"])):
                    raise ValueError(f"{clip['clip']}: reloj PTS del derivado incompatible")
            with source:
                for frame, (_, image) in zip(clip["frames"], source, strict=True):
                    if frame["status"] != "ok":
                        continue
                    pixels = image.tobytes()
                    frame["sha256"] = sha256(pixels).hexdigest()
                    target = stage / (frame["sha256"] + ".bgr")
                    if not target.exists():
                        target.write_bytes(pixels)
            if before is not None and snapshot(path) != before:
                raise ValueError(f"{clip['clip']}: derivado modificado")
            if not source.report()["schedule_complete"]:
                raise ValueError("Incomplete source")
        inspect_clips(clips)
        payload = json.dumps(clips, separators=(",", ":")).encode()
        if len(payload) > 8_000_000:
            raise ValueError("Manifest exceeds budget")
        (stage / "clips.json").write_bytes(payload)
        stage.rename(output)
    for split, labels in support.items():
        print(f"{split} missing usable windows: {sorted(TARGETS.keys() - labels)}")
    print(f"Usable blind window: {blind}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    import_clips(args.manifest, args.output)


if __name__ == "__main__":
    main()
