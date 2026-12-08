"""Import reviewed CVAT image collections into one-frame corpus sessions."""

import argparse
import io
from pathlib import Path
import tempfile
from typing import BinaryIO, TextIO

from .cvat_import import _uint, convert_images
from .object_dataset import FrameReader, _write_json, new_output
from .prepare_image_corpus import image_sessions


def convert_collection(
    source: BinaryIO, output: TextIO, manifest: BinaryIO, *,
    class_map: dict[str, int], reviewed: bool = False,
) -> dict:
    """Reuse the strict CVAT profile, preserving omitted images as missing labels.

    frame_NNNNNNNNNNNN.png maps to the Nth ordered manifest session, frame 0.
    CVAT image IDs do not define that mapping. No temporal meaning is implied.
    """
    sessions, digest = image_sessions(manifest)
    with tempfile.TemporaryFile(mode="w+b") as temporary:
        text = io.TextIOWrapper(temporary, encoding="utf-8", write_through=True)
        try:
            report = convert_images(source, text, session_id="collection",
                                    frame_count=len(sessions), class_map=class_map,
                                    reviewed=reviewed)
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
    return report | {"image_manifest_sha256": digest, "temporal_sequence": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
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
        with (new_output(args.output) as output, args.xml.open("rb") as source,
              args.manifest.open("rb") as manifest):
            result = convert_collection(source, output, manifest, class_map=mapping,
                                        reviewed=args.reviewed)
    except (ValueError, OSError):
        parser.exit(1, "CVAT collection: invalid input or I/O failure; no references published\n")
    print(f"Imported {result['records']} reviewed images; "
          f"{result['missing_annotation_frames']} remain unannotated.")


if __name__ == "__main__":
    main()
