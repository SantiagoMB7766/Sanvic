"""Audit a local development image archive without extracting or executing it."""

import argparse
import json
from pathlib import Path
import re
from typing import BinaryIO
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from .corpus_audit import CorpusManifest, audit_corpus
from .corpus_media import HASH_CHUNK_BYTES, _MediaIndex, _hash_stream
from .object_dataset import _JSONLReader, new_output

_MAX_ARCHIVE = 512 * 1024**2
_MAX_MEMBER = 32 * 1024**2
_MAX_EXPANDED = 768 * 1024**2
_MAX_MEMBERS = 4096
_MAX_IMAGES = 1000


def _inventory(archive: ZipFile, manifest: str, index: str, prefix: str, buffer: bytearray):
    with archive.open(manifest) as stream:
        reader = CorpusManifest(stream)
        sessions = list(reader.sessions())
    if len(sessions) > _MAX_IMAGES or any(s.frame_count != 1 for s in sessions):
        raise ValueError("Expected bounded one-image sessions")
    groups = {}
    digests = set()
    for session in sessions:
        if groups.setdefault(session.group_id, session.partition) != session.partition:
            raise ValueError("Group crosses partitions")
        if session.video_sha256 in digests:
            raise ValueError("Duplicate image digest")
        digests.add(session.video_sha256)
    with archive.open(index) as stream:
        media = _MediaIndex(stream)
        entries = list(media.entries())
    if [s.session_id for s in sessions] != [entry[0] for entry in entries]:
        raise ValueError("Image index does not match manifest")
    if len({entry[1] for entry in entries}) != len(entries):
        raise ValueError("Duplicate media path")
    total = 0
    for number, (session, (_, relative)) in enumerate(zip(sessions, entries)):
        if prefix == "prepared/" and relative != f"images/frame_{number:012d}.png":
            raise ValueError("Expected canonical prepared image index")
        info = archive.getinfo(prefix + relative)
        with archive.open(info) as stream:
            size, digest = _hash_stream(stream, info.file_size, buffer)
        if not size or size != info.file_size or digest != session.video_sha256:
            raise ValueError("Archived image bytes disagree with manifest")
        total += size
    return sessions, reader.sha256, media.sha256, total


def _provenance(archive, source, prepared):
    with archive.open("prepared/provenance.jsonl") as stream:
        reader = _JSONLReader(stream)
        header = reader._read_json()
        if type(header.get("schema_version")) is not int or header != {
            "kind": "image_preparation", "schema_version": 1,
            "source_manifest_sha256": source[1], "source_index_sha256": source[2],
        }:
            raise ValueError("Provenance does not identify source inventories")
        for original, image in zip(source[0], prepared[0]):
            row = reader._read_json()
            if (
                set(row) != {"kind", "session_id", "source_sha256", "png_sha256",
                             "source_size", "png_size"}
                or row["kind"] != "image" or row["session_id"] != original.session_id
                or row["source_sha256"] != original.video_sha256
                or row["png_sha256"] != image.video_sha256
            ):
                raise ValueError("Provenance image identity mismatch")
            before, after = row["source_size"], row["png_size"]
            for size, limit in ((before, 2**31 - 1), (after, 8192)):
                if (not isinstance(size, list) or len(size) != 2
                        or any(type(v) is not int or not 1 <= v <= limit for v in size)):
                    raise ValueError("Invalid declared image dimensions")
            if any(p > s for p, s in zip(after, before)):
                raise ValueError("Prepared dimensions exceed source")
        footer = reader._read_json()
        if (footer != {"kind": "end", "sessions": len(source[0])}
                or type(footer["sessions"]) is not int or stream.read(1)):
            raise ValueError("Invalid provenance footer")


def audit_bundle(stream: BinaryIO, expected_sha256: str) -> dict:
    """Check a stable archive against a separately retained expected digest.

    This is byte/structure validation, not decoding, licensing or human review.
    No archive member is extracted, executed, or interpreted as a filesystem path.
    """
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Expected SHA-256 must be lowercase hex")
    stream.seek(0, 2)
    length = stream.tell()
    if not 0 < length <= _MAX_ARCHIVE:
        raise ValueError("Archive byte budget exceeded")
    buffer = bytearray(HASH_CHUNK_BYTES)
    stream.seek(0)
    size, digest = _hash_stream(stream, length, buffer)
    if size != length or digest != expected_sha256:
        raise ValueError("Archive SHA-256 mismatch")
    stream.seek(0)
    with ZipFile(stream) as archive:
        infos = archive.infolist()
        if (not 1 <= len(infos) <= _MAX_MEMBERS
                or len({i.filename for i in infos}) != len(infos)
                or sum(i.file_size for i in infos) > _MAX_EXPANDED
                or any(i.file_size > _MAX_MEMBER or i.flag_bits & 1
                       or i.compress_type not in (ZIP_STORED, ZIP_DEFLATED) for i in infos)):
            raise ValueError("Invalid archive inventory or budget")
        source = _inventory(archive, "source-manifest.jsonl", "source-media-index.jsonl",
                            "source/", buffer)
        prepared = _inventory(archive, "prepared/manifest.jsonl", "prepared/media-index.jsonl",
                              "prepared/", buffer)
        source_keys = [(s.session_id, s.group_id, s.partition) for s in source[0]]
        prepared_keys = [(s.session_id, s.group_id, s.partition) for s in prepared[0]]
        if source_keys != prepared_keys:
            raise ValueError("Source and prepared sessions or groups differ")
        _provenance(archive, source, prepared)
        audits = []
        for name in ("preliminary-reference.jsonl", "prepared/unreviewed-reference.jsonl"):
            with archive.open("prepared/manifest.jsonl") as manifest, archive.open(name) as refs:
                audits.append(audit_corpus(manifest, refs))
        preliminary, unreviewed = audits
        if any(p["annotated_frames"] for p in unreviewed["partitions"].values()):
            raise ValueError("Unreviewed reference must remain empty")
    return {
        "schema_version": 1,
        "scope": "local_image_bundle_bytes_and_structure_only",
        "archive_sha256": digest,
        "archive_bytes": length,
        "members": len(infos),
        "images": len(source[0]),
        "source_bytes_verified": source[3],
        "prepared_bytes_verified": prepared[3],
        "provenance_linkage_verified": True,
        "preliminary_audit": preliminary,
        "unreviewed_audit": unreviewed,
        "decode_alignment_verified": False,
        "human_review_verified": False,
        "rights_verified": False,
        "group_independence_verified": False,
        "representativeness_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.archive.open("rb") as stream:
            result = audit_bundle(stream, args.expected_sha256)
        with new_output(args.report) as report:
            json.dump(result, report, indent=2, allow_nan=False)
            report.write("\n")
    except (ValueError, OSError, KeyError, BadZipFile, RuntimeError):
        parser.exit(1, "Image bundle audit failed; no report published\n")


if __name__ == "__main__":
    main()
