"""Prepare local, approved video clips for tools.action_dino_lab."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import tempfile

from tools.action_dino_lab import PROFILE, TARGETS, _fields, _ns, _unique, inspect_clips
from tools.physical_video_source import PhysicalVideoSource


def _plan(row: dict, root: Path) -> tuple[dict, PhysicalVideoSource]:
    _fields(row, "clip session group split permit duration frames video sha256 height width")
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
    owners = {}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        for row, (clip, source) in zip(rows, plans, strict=True):
            path = root / row["video"]
            if not path.is_file():
                raise ValueError(f"Missing video: clip {clip['clip']}")
            with path.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            if digest != row["sha256"]:
                raise ValueError(f"Video mismatch: clip {clip['clip']}")
            if owners.setdefault(digest, clip["split"]) != clip["split"]:
                raise ValueError("Split leakage")
            with source:
                for frame, (_, image) in zip(clip["frames"], source, strict=True):
                    if frame["status"] != "ok":
                        continue
                    pixels = image.tobytes()
                    frame["sha256"] = sha256(pixels).hexdigest()
                    target = stage / (frame["sha256"] + ".bgr")
                    if not target.exists():
                        target.write_bytes(pixels)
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
