"""Verify explicitly supplied local corpus bytes, without decoding or inference."""

import argparse
from collections.abc import Iterator
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import BinaryIO

from .corpus_audit import MAX_SESSIONS, PARTITIONS, CorpusManifest
from .object_dataset import _JSONLReader, new_output, validate_session


HASH_CHUNK_BYTES = 1024 * 1024
DEFAULT_FILE_BYTES = 1024**3
DEFAULT_TOTAL_BYTES = 4 * 1024**3


def _relative_path(value: object) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value.encode("utf-8")) > 1024
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
        or any(c in value for c in ("\\", ":"))
        or any(part in ("", ".", "..") for part in value.split("/"))
    ):
        raise ValueError("Invalid relative media path")
    return value


class _MediaIndex(_JSONLReader):
    """Private path mapping, separate from the shared corpus manifest schema."""

    def __init__(self, stream: BinaryIO) -> None:
        super().__init__(stream)
        header = self._read_json()
        if (
            set(header) != {"kind", "schema_version"}
            or header["kind"] != "media_index"
            or type(header["schema_version"]) is not int
            or header["schema_version"] != 1
        ):
            raise ValueError("Invalid media index header")
        self.sha256: str | None = None

    def entries(self) -> Iterator[tuple[str, str]]:
        count, last = 0, ""
        while True:
            row = self._read_json()
            if row.get("kind") == "end":
                if (
                    set(row) != {"kind", "sessions"}
                    or type(row["sessions"]) is not int
                    or row["sessions"] != count
                    or not count
                    or self.stream.read(1)
                ):
                    raise ValueError("Invalid media index footer or trailing data")
                self.sha256 = self._hash.hexdigest()
                return
            if set(row) != {"kind", "session_id", "relative_path"} or row["kind"] != "media":
                raise ValueError("Invalid media index entry")
            validate_session(row["session_id"])
            relative = _relative_path(row["relative_path"])
            if row["session_id"] <= last:
                raise ValueError("Media index sessions must be unique and strictly ordered")
            last = row["session_id"]
            count += 1
            if count > MAX_SESSIONS:
                raise ValueError("Media index exceeds session capacity")
            yield last, relative


def _signature(value: os.stat_result) -> tuple[int, ...]:
    return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns


def _same_open_file(path: os.stat_result, descriptor: os.stat_result) -> bool:
    if os.name != "nt":
        return _signature(path) == _signature(descriptor)
    # Windows path and descriptor views can disagree on the meaning of ctime.
    # Compare ctime within each view, never drop device, file ID, size or mtime.
    return bool(path.st_dev and path.st_ino
                and _signature(path)[:4] == _signature(descriptor)[:4]
                and getattr(path, "st_birthtime_ns", None)
                == getattr(descriptor, "st_birthtime_ns", None))


def _hash_stream(handle: BinaryIO, limit: int, buffer: bytearray) -> tuple[int, str]:
    """Use a reusable read buffer; allow only one extra byte to detect growth."""
    digest, size = hashlib.sha256(), 0
    view = memoryview(buffer)
    while True:
        count = handle.readinto(view[: min(len(view), limit - size + 1)])
        if count == 0:
            break
        size += count
        if size > limit:
            raise ValueError("Media byte budget exceeded while reading")
        digest.update(view[:count])
    return size, digest.hexdigest()


def _hash_local(
    root: Path, relative: str, expected: str, limit: int, buffer: bytearray
) -> tuple[int, tuple[int, int]]:
    """One regular file at a time; bound reads even if its length grows.

    Files must stay stable during verification. Path resolution and stat checks
    detect ordinary changes, not all races in a hostile concurrent filesystem.
    O_NONBLOCK avoids waiting on a FIFO substituted immediately before open on
    supporting platforms. This is not a deadline for filesystem I/O.
    """
    candidate = (root / relative).resolve(strict=True)
    if not candidate.is_relative_to(root):
        raise ValueError("Media path is outside the explicit root")
    before = candidate.stat()
    if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
        raise ValueError("Media must be a nonempty regular file within the byte budget")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(candidate, flags), "rb", buffering=0) as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or not _same_open_file(before, opened):
            raise ValueError("Media changed before verification")
        size, digest = _hash_stream(handle, limit, buffer)
        after = os.fstat(handle.fileno())
    if (
        size != before.st_size
        or _signature(after) != _signature(opened)
        or not _same_open_file(before, after)
        or (root / relative).resolve(strict=True) != candidate
        or _signature(candidate.stat()) != _signature(before)
    ):
        raise ValueError("Media changed during verification")
    if digest != expected:
        raise ValueError("Local media SHA-256 disagrees with corpus manifest")
    return size, (opened.st_dev, opened.st_ino)


def verify_media(
    manifest: BinaryIO,
    media_index: BinaryIO,
    media_root: Path,
    *,
    max_file_bytes: int = DEFAULT_FILE_BYTES,
    max_total_bytes: int = DEFAULT_TOTAL_BYTES,
) -> dict:
    """Validate complete inventories and hash local files with one shared buffer.

    No paths, session IDs or per-file hashes are included in the returned report.
    A successful result binds the checked bytes to this exact manifest, not to
    future reads. Run corpus_audit separately for groups/annotation coverage.
    """
    if any(type(n) is not int or not 1 <= n < 2**63 for n in (max_file_bytes, max_total_bytes)):
        raise ValueError("Invalid media byte budgets")
    root = Path(media_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected an explicit local media directory")
    inventory, index = CorpusManifest(manifest), _MediaIndex(media_index)
    entries = iter(index.entries())
    buffer = bytearray(HASH_CHUNK_BYTES)
    fingerprints: set[str] = set()
    files: set[tuple[int, int]] = set()
    totals = {part: {"sessions": 0, "verified_bytes": 0} for part in PARTITIONS}
    checked = 0
    for session in inventory.sessions():
        entry = next(entries, None)
        if entry is None or entry[0] != session.session_id:
            raise ValueError("Media index and manifest require identical ordered sessions")
        if session.video_sha256 in fingerprints:
            raise ValueError("Duplicate declared media fingerprint")
        size, identity = _hash_local(
            root, entry[1], session.video_sha256,
            min(max_file_bytes, max_total_bytes - checked), buffer,
        )
        if identity in files:
            raise ValueError("Duplicate local media file")
        fingerprints.add(session.video_sha256)
        files.add(identity)
        checked += size
        totals[session.partition]["sessions"] += 1
        totals[session.partition]["verified_bytes"] += size
    if next(entries, None) is not None:
        raise ValueError("Media index has a session absent from manifest")
    return {
        "schema_version": 1,
        "verification": "local_media_sha256_v1",
        "media_bytes_verified": True,
        "decode_alignment_verified": False,
        "rights_verified": False,
        "group_independence_verified": False,
        "manifest_sha256": inventory.sha256,
        "media_index_sha256": index.sha256,
        "verified_bytes": checked,
        "sessions_verified": len(fingerprints),
        "partitions": totals,
        "budgets": {"max_file_bytes": max_file_bytes, "max_total_bytes": max_total_bytes},
        "hash_buffer_bytes": HASH_CHUNK_BYTES,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--media-index", type=Path, required=True)
    parser.add_argument("--media-root", type=Path, required=True)
    parser.add_argument("--max-file-bytes", type=int, default=DEFAULT_FILE_BYTES)
    parser.add_argument("--max-total-bytes", type=int, default=DEFAULT_TOTAL_BYTES)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        with ExitStack() as stack:
            report = stack.enter_context(new_output(args.report)) if args.report else None
            manifest = stack.enter_context(args.manifest.open("rb"))
            index = stack.enter_context(args.media_index.open("rb"))
            result = verify_media(
                manifest, index, args.media_root,
                max_file_bytes=args.max_file_bytes, max_total_bytes=args.max_total_bytes,
            )
            text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
            if report is not None:
                report.write(text)
        print(text, end="")
    except (ValueError, OSError, RuntimeError):
        parser.exit(1, "Corpus media: invalid input, changed media or I/O failure; no verification published\n")


if __name__ == "__main__":
    main()
