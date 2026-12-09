"""Prepare an offline metadata review queue for Open Images V6 candidates."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from typing import BinaryIO
from urllib.parse import urlsplit

from .object_dataset import new_output
from .open_images_candidates import IMAGE_ID, MID

FIELDS = (
    "ImageID", "Subset", "OriginalURL", "OriginalLandingURL", "License",
    "AuthorProfileURL", "Author", "Title", "OriginalSize", "OriginalMD5",
    "Thumbnail300KURL", "Rotation",
)
SUBSETS = ("train", "validation", "test")
MAX_CANDIDATE_BYTES = 4 * 1024 * 1024
MAX_RECORD_BYTES = 64 * 1024
MAX_SELECTED_BYTES = 32 * 1024 * 1024
DECLARED_LICENSES = {
    f"{scheme}://creativecommons.org/licenses/by/2.0{suffix}"
    for scheme in ("http", "https") for suffix in ("", "/")
}


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate candidate JSON key")
        result[key] = value
    return result


def _candidate_ids(stream: BinaryIO) -> tuple[dict[str, list[str]], str]:
    data = bytearray()
    while chunk := stream.read(min(65536, MAX_CANDIDATE_BYTES + 1 - len(data))):
        data.extend(chunk)
        if len(data) > MAX_CANDIDATE_BYTES:
            raise ValueError("Candidate JSON budget exceeded")
    doc = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
    if (
        not isinstance(doc, dict)
        or type(doc.get("schema_version")) is not int
        or doc["schema_version"] != 1
        or doc.get("scope") != "open_images_v6_positive_candidates_only"
        or any(doc.get(key) is not False for key in (
            "rights_verified", "references_complete",
            "group_independence_verified", "representativeness_verified",
        ))
    ):
        raise ValueError("Expected unverified V6 candidate selection")
    limit, classes = doc.get("per_class_limit"), doc.get("classes")
    if (
        type(limit) is not int or not 1 <= limit <= 1000
        or not isinstance(classes, list) or not 1 <= len(classes) <= 64
    ):
        raise ValueError("Invalid candidate classes or limits")
    result: dict[str, list[str]] = {}
    labels: set[str] = set()
    for item in classes:
        if not isinstance(item, dict):
            raise ValueError("Invalid candidate class")
        label, ids = item.get("label_mid"), item.get("image_ids")
        if (
            not isinstance(label, str) or not MID.fullmatch(label)
            or label in labels or not isinstance(ids, list) or len(ids) > limit
            or any(not isinstance(i, str) or not IMAGE_ID.fullmatch(i) for i in ids)
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("Invalid candidate class or image IDs")
        labels.add(label)
        for ident in ids:
            result.setdefault(ident, []).append(label)
    return result, hashlib.sha256(data).hexdigest()


class _BoundedLines:
    """Budget a whole logical CSV record, including quoted physical lines."""

    def __init__(self, stream: BinaryIO) -> None:
        self.stream = stream
        self.record_bytes = 0
        self.digest = hashlib.sha256()

    def __iter__(self) -> _BoundedLines:
        return self

    def __next__(self) -> str:
        raw = self.stream.readline(MAX_RECORD_BYTES - self.record_bytes + 1)
        if not raw:
            raise StopIteration
        self.record_bytes += len(raw)
        if self.record_bytes > MAX_RECORD_BYTES:
            raise ValueError("Metadata CSV record budget exceeded")
        self.digest.update(raw)
        return raw.decode("utf-8")


def _web_url(value: str) -> bool:
    if any(ord(c) <= 32 or ord(c) == 127 or c.isspace() for c in value):
        return False
    try:
        url = urlsplit(value)
        # Accessing port validates numeric syntax and the allowed range.
        port = url.port
        return (
            url.scheme in {"http", "https"} and bool(url.hostname)
            and (port is None or 0 <= port <= 65535)
            and url.username is None and url.password is None
            and "\\" not in value
        )
    except ValueError:
        return False


def build_review_queue(
    candidates: BinaryIO, metadata: BinaryIO, *, subset: str,
    max_rows: int = 20_000_000,
) -> dict:
    """Join declared metadata only; never grant rights or download an image."""
    if subset not in SUBSETS or type(max_rows) is not int or not 1 <= max_rows <= 50_000_000:
        raise ValueError("Invalid metadata selection settings")
    ids, candidate_digest = _candidate_ids(candidates)
    lines = _BoundedLines(metadata)
    reader = csv.reader(lines, strict=True)
    header = next(reader, None)
    if header is None or len(header) != len(set(header)) or not set(FIELDS).issubset(header):
        raise ValueError("Invalid image metadata CSV header")
    indices = [header.index(field) for field in FIELDS]
    found: dict[str, dict] = {}
    scanned = selected_bytes = 0
    while True:
        lines.record_bytes = 0
        row = next(reader, None)
        if row is None:
            break
        scanned += 1
        if scanned > max_rows or len(row) != len(header):
            raise ValueError("Metadata row budget or width exceeded")
        ident = row[indices[0]]
        if ident not in ids:
            continue
        if ident in found:
            raise ValueError("Duplicate selected image metadata")
        selected_bytes += lines.record_bytes
        if selected_bytes > MAX_SELECTED_BYTES:
            raise ValueError("Selected metadata byte budget exceeded")
        fields = {field: row[i] for field, i in zip(FIELDS[1:], indices[1:])}
        reasons = []
        if fields["Subset"] != subset:
            reasons.append("subset_mismatch")
        if fields["License"] not in DECLARED_LICENSES:
            reasons.append("license_not_declared_cc_by_2_0")
        for field in ("OriginalURL", "OriginalLandingURL"):
            if not _web_url(fields[field]):
                reasons.append(f"invalid_{field}")
        if not fields["Author"].strip():
            reasons.append("missing_author")
        found[ident] = {
            "metadata": fields,
            "status": "needs_metadata_resolution" if reasons else "manual_review_required",
            "reasons": reasons,
        }
    entries = []
    for ident in sorted(ids):
        entry = found.get(ident, {
            "metadata": None, "status": "metadata_missing",
            "reasons": ["image_id_not_in_metadata"],
        })
        entries.append({"image_id": ident, "label_mids": sorted(ids[ident]), **entry})
    return {
        "schema_version": 1,
        "scope": "open_images_v6_metadata_review_queue_only",
        "expected_subset": subset,
        "candidate_sha256": candidate_digest,
        "metadata_sha256": lines.digest.hexdigest(),
        "rows_scanned": scanned,
        "unique_candidates": len(ids),
        "metadata_found": len(found),
        "metadata_missing": len(ids) - len(found),
        "manual_review_required": sum(e["status"] == "manual_review_required" for e in entries),
        "rights_verified": False,
        "references_complete": False,
        "group_independence_verified": False,
        "representativeness_verified": False,
        "entries": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--subset", choices=SUBSETS, required=True)
    parser.add_argument("--max-rows", type=int, default=20_000_000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if not args.candidates.is_file() or not args.metadata.is_file():
            raise ValueError("Expected local input files")
        with args.candidates.open("rb") as candidates, args.metadata.open("rb") as metadata:
            report = build_review_queue(
                candidates, metadata, subset=args.subset, max_rows=args.max_rows,
            )
        with new_output(args.output) as output:
            json.dump(report, output, ensure_ascii=True, indent=2, allow_nan=False)
            output.write("\n")
    except (OSError, ValueError, csv.Error, RecursionError):
        print("Metadata review queue failed; check input, budgets and output.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
