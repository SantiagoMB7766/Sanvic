"""Import reviewed CVAT image collections into one-frame corpus sessions."""

import argparse
from contextlib import ExitStack
import io
from pathlib import Path
import tempfile
from typing import BinaryIO, TextIO

from .corpus_audit import CorpusSession, _SHA256
from .cvat_import import _uint, convert_images
from .object_dataset import FrameReader, _JSONLReader, _write_json, new_output
from .prepare_image_corpus import image_sessions


def _valid_digest(value: object) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _size(value: object, limit: int) -> tuple[int, int]:
    if (not isinstance(value, list) or len(value) != 2
            or any(type(n) is not int or not 1 <= n <= limit for n in value)):
        raise ValueError("Invalid prepared image provenance dimensions")
    return value[0], value[1]


def _prepared_sizes(
    stream: BinaryIO, sessions: list[CorpusSession],
) -> tuple[tuple[tuple[int, int], ...], str]:
    """Bind the existing provenance rows to the ordered prepared manifest."""
    reader = _JSONLReader(stream)
    header = reader._read_json()
    if (set(header) != {"kind", "schema_version", "source_manifest_sha256", "source_index_sha256"}
            or header["kind"] != "image_preparation"
            or type(header["schema_version"]) is not int or header["schema_version"] != 1
            or not _valid_digest(header["source_manifest_sha256"])
            or not _valid_digest(header["source_index_sha256"])):
        raise ValueError("Invalid prepared image provenance header")
    sizes = []
    for session in sessions:
        row = reader._read_json()
        if (set(row) != {"kind", "session_id", "source_sha256", "png_sha256", "source_size", "png_size"}
                or row["kind"] != "image" or row["session_id"] != session.session_id
                or row["png_sha256"] != session.video_sha256
                or not _valid_digest(row["source_sha256"])):
            raise ValueError("Prepared provenance does not match manifest")
        source_size = _size(row["source_size"], 2**31 - 1)
        png_size = _size(row["png_size"], 8192)
        if any(p > s for p, s in zip(png_size, source_size)):
            raise ValueError("Prepared PNG exceeds source dimensions")
        sizes.append(png_size)
    footer = reader._read_json()
    if (set(footer) != {"kind", "sessions"} or footer["kind"] != "end"
            or type(footer["sessions"]) is not int or footer["sessions"] != len(sessions)
            or stream.read(1)):
        raise ValueError("Invalid prepared image provenance footer or trailing data")
    return tuple(sizes), reader._hash.hexdigest()


def convert_collection(
    source: BinaryIO, output: TextIO, manifest: BinaryIO, *,
    class_map: dict[str, int], reviewed: bool = False,
    provenance: BinaryIO | None = None,
) -> dict:
    """Reuse the strict CVAT profile, preserving omitted images as missing labels.

    frame_NNNNNNNNNNNN.png maps to the Nth ordered manifest session, frame 0.
    CVAT image IDs do not define that mapping. No temporal meaning is implied.
    Optional preparation provenance checks declared dimensions, not media bytes.
    """
    sessions, digest = image_sessions(manifest)
    sizes, provenance_digest = (
        _prepared_sizes(provenance, sessions) if provenance is not None else (None, None)
    )
    dimension_metadata = (
        {"image_provenance_sha256": provenance_digest, "prepared_dimensions_checked": True}
        if provenance_digest is not None else {}
    )
    with tempfile.TemporaryFile(mode="w+b") as temporary:
        text = io.TextIOWrapper(temporary, encoding="utf-8", write_through=True)
        try:
            report = convert_images(source, text, session_id="collection",
                                    frame_count=len(sessions), class_map=class_map,
                                    reviewed=reviewed, expected_sizes=sizes)
        finally:
            text.detach()
        temporary.seek(0)
        reader = FrameReader(temporary, "reference")
        _write_json(output, {"kind": "manifest", "schema_version": 1,
                            "role": "reference", "metadata": {
                                "source_format": "cvat_image_collection_1_1_reviewed",
                                "source_sha256": report["source_sha256"],
                                "image_manifest_sha256": digest,
                                "review_confirmed_by_operator": True,
                                "temporal_sequence": False,
                                **dimension_metadata,
                            }})
        count = 0
        for frame in reader:
            _write_json(output, {
                "kind": "frame", "session_id": sessions[frame.frame_index].session_id,
                "frame_index": 0, "objects": [
                    {"class_id": obj.class_id,
                     "box": [obj.box.x1, obj.box.y1, obj.box.x2, obj.box.y2]}
                    for obj in frame.reference
                ],
            })
            count += 1
        _write_json(output, {"kind": "end", "records": count})
    return report | {"image_manifest_sha256": digest, "temporal_sequence": False} | dimension_metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--provenance", type=Path,
                        help="Check declared sizes against prepared provenance.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", action="append", required=True, metavar="NAME=ID")
    parser.add_argument("--reviewed", action="store_true")
    args = parser.parse_args()
    try:
        mapping = {}
        for label in args.label:
            name, sep, value = label.rpartition("=")
            if not sep or name in mapping:
                raise ValueError("Expected unique NAME=ID mappings")
            mapping[name] = _uint(value, 79)
        with ExitStack() as stack:
            output = stack.enter_context(new_output(args.output))
            source = stack.enter_context(args.xml.open("rb"))
            manifest = stack.enter_context(args.manifest.open("rb"))
            provenance = stack.enter_context(args.provenance.open("rb")) if args.provenance else None
            result = convert_collection(source, output, manifest, class_map=mapping,
                                        reviewed=args.reviewed, provenance=provenance)
    except (ValueError, OSError):
        parser.exit(1, "CVAT collection: invalid input or I/O failure; no references published\n")
    print(f"Imported {result['records']} reviewed images; "
          f"{result['missing_annotation_frames']} remain unannotated.")


if __name__ == "__main__":
    main()
