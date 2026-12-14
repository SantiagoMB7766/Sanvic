"""Private TRAIN/DEV development inventory. No pixels, predictions or fitting."""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

from tools.action_dino_import import _plan, check_segment_lineage
from tools.action_dino_lab import TARGETS, WINDOW, _boundary, _unique, inspect_clips


def read(path: Path) -> list[dict]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid manifest")
    with path.open("rb") as stream:
        raw = stream.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Manifest budget exceeded")
    rows = json.loads(raw, object_pairs_hook=_unique)
    if (not isinstance(rows, list) or not 1 <= len(rows) <= 64
            or any(not isinstance(row, dict) or row.get("split") not in ("train", "dev") for row in rows)):
        raise ValueError("Expected separate TRAIN/DEV-only manifest")
    return rows


def inventory(manifest: Path, batch: Path | None = None) -> dict:
    rows = read(manifest)
    clips = [_plan(row, manifest.parent)[0] for row in rows]
    usable, _ = inspect_clips(clips, before_decode=True)
    check_segment_lineage(rows)
    if len({row["sha256"] for row in rows}) != len(rows):
        raise ValueError("Duplicate video")
    if batch is not None:
        decoded = read(batch)
        inspect_clips(decoded)
        for clip in decoded:
            for frame in clip["frames"]:
                frame.pop("sha256", None)
        if decoded != clips:
            raise ValueError("Source and decoded manifests disagree")
    report = {}
    payload = 0
    for split in ("train", "dev"):
        subset = [c for c in clips if c["split"] == split]
        labels = Counter()
        breaks = Counter()
        short = Counter()
        for clip in subset:
            previous = None
            run = 0
            for frame in clip["frames"]:
                boundary = _boundary(previous, frame)
                if boundary:
                    breaks[boundary] += 1
                if frame["status"] != "ok":
                    breaks[frame["status"]] += 1
                    run = 0
                else:
                    payload += frame["width"] * frame["height"] * 3
                    run = 1 if boundary else run+1
                    if run >= WINDOW:
                        labels[frame["target"]] += 1
                    elif frame["target"] in ("lift", "place"):
                        short[frame["target"]] += 1
                previous = frame
        report[split] = dict(clips=len(subset), sessions=len({c["session"] for c in subset}),
                             groups=len({c["group"] for c in subset}), boundaries=dict(breaks),
                             overlapping_window_targets=dict(labels), action_frames_in_warmup=dict(short),
                             missing_targets=sorted(TARGETS.keys() - usable[split]))
    return dict(splits=report, bgr_bytes_before_deduplication=payload,
                free_bytes_on_input_volume=shutil.disk_usage(manifest.parent).free,
                checked_frame_digest_ownership=batch is not None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--batch", type=Path, help="Corresponding imported clips.json")
    args = parser.parse_args()
    try:
        print(json.dumps(inventory(args.manifest, args.batch), indent=2))
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        parser.error("Revisa permisos, reloj, formato y separación de vídeos, grupos y cuadros TRAIN/DEV.")


if __name__ == "__main__":
    main()
