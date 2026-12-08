"""Bounded offline selection of positive Open Images V6 candidate image IDs."""

from __future__ import annotations

import argparse
import csv
import heapq
import json
from pathlib import Path
import re
import sys
from typing import BinaryIO

from .object_dataset import new_output


MID = re.compile(r"/[mg]/[A-Za-z0-9_]{1,64}")
IMAGE_ID = re.compile(r"[0-9a-f]{16}")
REQUIRED = (
    "ImageID", "Source", "LabelName", "Confidence",
    "XMin", "XMax", "YMin", "YMax",
    "IsOccluded", "IsTruncated", "IsGroupOf", "IsDepiction", "IsInside",
)
MAX_LINE = 16384


def _row(stream: BinaryIO) -> list[str] | None:
    raw = stream.readline(MAX_LINE + 1)
    if not raw:
        return None
    if len(raw) > MAX_LINE:
        raise ValueError("CSV line budget exceeded")
    return next(csv.reader([raw.decode("utf-8").rstrip("\r\n")], strict=True))


def select_candidates(
    stream: BinaryIO, labels: list[str], *, per_class: int = 100,
    max_rows: int = 20_000_000,
) -> dict:
    """Return bounded, deterministic positive candidates, not reference annotations."""
    if (
        not 1 <= len(labels) <= 64
        or len(set(labels)) != len(labels)
        or any(not MID.fullmatch(label) for label in labels)
        or type(per_class) is not int or not 1 <= per_class <= 1000
        or type(max_rows) is not int or not 1 <= max_rows <= 50_000_000
    ):
        raise ValueError("invalid candidate selection settings")
    header = _row(stream)
    if (
        header is None or len(header) != len(set(header))
        or not set(REQUIRED).issubset(header)
    ):
        raise ValueError("invalid bounding box CSV header")
    indices = [header.index(key) for key in REQUIRED]
    heaps: dict[str, list[int]] = {label: [] for label in labels}
    selected: dict[str, set[int]] = {label: set() for label in labels}
    counts = dict.fromkeys(labels, 0)
    excluded = dict.fromkeys(labels, 0)
    scanned = 0
    while (row := _row(stream)) is not None:
        scanned += 1
        if scanned > max_rows:
            raise ValueError("CSV row budget exceeded")
        if len(row) != len(header):
            raise ValueError("invalid CSV row width")
        label = row[indices[2]]
        if label not in heaps:
            continue
        image, source, _, confidence, xmin, xmax, ymin, ymax, *flags = (
            row[i] for i in indices
        )
        if (
            not IMAGE_ID.fullmatch(image)
            or source not in {"xclick", "activemil"}
            or confidence != "1"
            or any(flag not in {"-1", "0", "1"} for flag in flags)
        ):
            raise ValueError("invalid selected annotation")
        x0, x1, y0, y1 = map(float, (xmin, xmax, ymin, ymax))
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError("invalid selected bounding box")
        if any(flag != "0" for flag in flags[2:]):
            excluded[label] += 1
            continue
        counts[label] += 1
        ident = int(image, 16)
        heap, members = heaps[label], selected[label]
        if ident in members:
            continue
        if len(heap) < per_class:
            heapq.heappush(heap, -ident)
            members.add(ident)
        elif ident < -heap[0]:
            members.remove(-heapq.heapreplace(heap, -ident))
            members.add(ident)
    return {
        "schema_version": 1,
        "scope": "open_images_v6_positive_candidates_only",
        "rows_scanned": scanned,
        "per_class_limit": per_class,
        "classes": [
            {
                "label_mid": label,
                "eligible_box_rows": counts[label],
                "excluded_box_rows": excluded[label],
                "image_ids": [f"{i:016x}" for i in sorted(selected[label])],
            }
            for label in sorted(labels)
        ],
        "rights_verified": False,
        "references_complete": False,
        "group_independence_verified": False,
        "representativeness_verified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boxes", type=Path, required=True)
    parser.add_argument("--label", action="append", required=True)
    parser.add_argument("--per-class", type=int, default=100)
    parser.add_argument("--max-rows", type=int, default=20_000_000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if not args.boxes.is_file():
            raise ValueError("expected local CSV file")
        with new_output(args.output) as output, args.boxes.open("rb") as stream:
            result = select_candidates(
                stream, args.label, per_class=args.per_class, max_rows=args.max_rows,
            )
            json.dump(result, output, indent=2, allow_nan=False)
            output.write("\n")
    except (OSError, ValueError, csv.Error):
        print("Candidate selection failed; check CSV, limits and output.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
