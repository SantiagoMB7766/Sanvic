"""Import a bounded, reviewed CVAT for images 1.1 export into reference JSONL."""

import argparse
import hashlib
import math
from pathlib import Path
import re
from typing import BinaryIO, TextIO
import xml.etree.ElementTree as ET

from .object_dataset import _write_json, new_output, validate_session
from .object_evaluation import Box

MAX_XML_BYTES = 4 * 1024 * 1024
MAX_IMAGES = 20000
MAX_BOXES = 500
_FRAME_NAME = re.compile(r"frame_([0-9]{12})\.png", re.ASCII)


def _uint(text: str | None, limit: int) -> int:
    if text is None or not re.fullmatch(r"[0-9]{1,15}", text):
        raise ValueError("Invalid CVAT integer")
    value = int(text)
    if value > limit:
        raise ValueError("CVAT integer exceeds limit")
    return value


def convert_images(
    source: BinaryIO,
    output: TextIO,
    *,
    session_id: str,
    frame_count: int,
    class_map: dict[str, int],
    reviewed: bool = False,
    expected_sizes: tuple[tuple[int, int], ...] | None = None,
) -> dict:
    """One explicitly reviewed task; optionally check declared frame sizes."""
    validate_session(session_id)
    if reviewed is not True:
        raise ValueError("Explicit review confirmation required")
    if type(frame_count) is not int or not 1 <= frame_count < 2**63:
        raise ValueError("Invalid declared decoded frame count")
    if expected_sizes is not None and (
        type(expected_sizes) is not tuple
        or len(expected_sizes) != frame_count
        or any(type(size) is not tuple or len(size) != 2
               or any(type(n) is not int or not 1 <= n <= 100000 for n in size)
               for size in expected_sizes)
    ):
        raise ValueError("Invalid expected CVAT image dimensions")
    if (
        not isinstance(class_map, dict)
        or not 1 <= len(class_map) <= 80
        or any(
            not isinstance(k, str) or not k or len(k) > 128
            or type(v) is not int or not 0 <= v < 80
            for k, v in class_map.items()
        )
    ):
        raise ValueError("Invalid explicit class mapping")
    # Binary streams may return fewer bytes than requested before EOF.
    # A single read can silently ignore trailing XML or exceed the budget
    # on the following read. Accumulate at most the declared cap plus one.
    # The owned buffer also supports membership, UTF-8 decoding and SHA-256;
    # do not allocate another full bytes copy before parsing.
    raw = bytearray()
    while len(raw) <= MAX_XML_BYTES:
        chunk = source.read(min(65536, MAX_XML_BYTES + 1 - len(raw)))
        if not isinstance(chunk, bytes):
            raise ValueError("Expected a blocking binary XML stream")
        if not chunk:
            break
        raw.extend(chunk)
    if len(raw) > MAX_XML_BYTES or b"\0" in raw or b"<!" in raw:
        # Strict UTF-8 only; reject DTD, entity declarations, CDATA and comments
        # before invoking the parser. No ZIP, network, or paths are resolved.
        raise ValueError("Unsupported or oversized CVAT XML")
    try:
        text = raw.decode("utf-8-sig")
        digest = hashlib.sha256(raw).hexdigest()
        # The XML tree does not need the original bytes. Release the input
        # buffer before parsing and the decoded text as soon as parsing ends.
        del raw
        root = ET.fromstring(text)
        del text
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError("Invalid CVAT XML") from exc
    if (
        root.tag != "annotations"
        or len(root.findall("version")) != 1
        or root.findtext("version") != "1.1"
        or len(root.findall("meta")) != 1
        or len(root.findall("meta/task")) != 1
        or root.attrib
        or (root.text or "").strip()
        or any((child.tail or "").strip() for child in root)
        or any(child.tag not in ("version", "meta", "image") for child in root)
    ):
        raise ValueError("Expected unflipped CVAT for images 1.1 task")
    task = root.find("meta/task")
    # Critical fields must be unique scalar values, not the first of
    # conflicting declarations or a value with nested markup.
    for parent, key, expected in (
        (root, "version", "1.1"),
        (task, "mode", "annotation"),
        (task, "flipped", "False"),
        (task, "size", None),
    ):
        nodes = parent.findall(key)
        if (len(nodes) != 1 or len(nodes[0]) or nodes[0].attrib
                or (expected is not None and nodes[0].text != expected)):
            raise ValueError("Ambiguous CVAT task metadata")
    declared = _uint(task.findtext("size"), MAX_IMAGES)
    if not declared or declared != len(root.findall("image")):
        raise ValueError("Incomplete or oversized CVAT image task")
    last = -1
    ids: set[int] = set()
    records = boxes = 0
    _write_json(output, {
        "kind": "manifest", "schema_version": 1, "role": "reference",
        "metadata": {
            "source_format": "cvat_images_1_1_reviewed",
            "source_sha256": digest,
            "declared_frame_count": frame_count,
            "review_confirmed_by_operator": True,
        },
    })
    for image in root.iterfind("image"):
        if (set(image.attrib) != {"id", "name", "width", "height"}
                or (image.text or "").strip()
                or any((child.tail or "").strip() for child in image)):
            raise ValueError("Unsupported CVAT image metadata")
        match = _FRAME_NAME.fullmatch(image.get("name", ""))
        if match is None:
            raise ValueError("Expected canonical decoded frame filename")
        index = int(match[1])
        image_id = _uint(image.get("id"), 2**53 - 1)
        if index <= last or index >= frame_count or image_id in ids:
            raise ValueError("Unordered, duplicate or out-of-range CVAT frame")
        ids.add(image_id)
        last = index
        width = _uint(image.get("width"), 100000)
        height = _uint(image.get("height"), 100000)
        if not width or not height or len(image) > MAX_BOXES:
            raise ValueError("Invalid dimensions or frame box capacity")
        if expected_sizes is not None and (width, height) != expected_sizes[index]:
            raise ValueError("CVAT dimensions disagree with prepared image provenance")
        objects = []
        for shape in image:
            if (
                shape.tag != "box"
                or len(shape)
                or (shape.text or "").strip()
                or set(shape.attrib) - {
                    "label", "xtl", "ytl", "xbr", "ybr", "occluded",
                    "z_order", "source", "rotation",
                }
                or shape.get("occluded") not in ("0", "1")
                or shape.get("label") not in class_map
            ):
                raise ValueError("Unsupported or unmapped CVAT annotation")
            try:
                coords = [float(shape.attrib[k]) for k in ("xtl", "ytl", "xbr", "ybr")]
                rotation = float(shape.get("rotation", "0"))
            except (ValueError, KeyError, OverflowError) as exc:
                raise ValueError("Invalid CVAT rectangle") from exc
            if rotation != 0 or not all(math.isfinite(v) for v in coords):
                raise ValueError("Expected finite axis-aligned rectangle")
            # Check pixel bounds before division: a negative subnormal can
            # underflow to -0.0 after normalization and pass Box validation.
            if not (0 <= coords[0] < coords[2] <= width
                    and 0 <= coords[1] < coords[3] <= height):
                raise ValueError("CVAT rectangle outside image bounds")
            box = Box(
                coords[0] / width, coords[1] / height,
                coords[2] / width, coords[3] / height,
            )
            objects.append({
                "class_id": class_map[shape.attrib["label"]],
                "box": [box.x1, box.y1, box.x2, box.y2],
            })
        _write_json(output, {
            "kind": "frame", "session_id": session_id,
            "frame_index": index, "objects": objects,
        })
        records += 1
        boxes += len(objects)
    _write_json(output, {"kind": "end", "records": records})
    return {
        "records": records, "boxes": boxes,
        "missing_annotation_frames": frame_count - records,
        "source_sha256": digest,
        "media_alignment_verified": False,
        "rights_verified": False,
        "independent_review_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--frame-count", type=int, required=True)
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
        with new_output(args.output) as output, args.xml.open("rb") as source:
            result = convert_images(
                source, output, session_id=args.session_id,
                frame_count=args.frame_count, class_map=mapping,
                reviewed=args.reviewed,
            )
    except (ValueError, OSError) as exc:
        parser.exit(1, f"CVAT import: {exc}\n")
    print(f"Imported {result['records']} reviewed frames; "
          f"{result['missing_annotation_frames']} remain unannotated.")


if __name__ == "__main__":
    main()
