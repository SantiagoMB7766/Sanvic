"""Opt-in BZIP2 profile for one approved member of the public ShelfWise ZIP.

Indexing and reading are separate network operations. The trusted caller
authenticates the exact selection outside this module; neither operation
establishes rights, a whole-file digest, image safety or a Bottle label.
"""

import bz2
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import re
import struct
import tempfile
from typing import BinaryIO
import zipfile
import zlib

from tools.shelfwise_range import (
    RangeReader, _entries, _source_url, _valid_etag, shelfwise_reader,
)


_BLOCK = 1024 * 1024
_LOCAL = struct.Struct("<4s3H4I2H")  # combined DOS time/date, CRC and two sizes
_JSON = "annotations.json"
_JPEG = re.compile(r"(?:0|[1-9][0-9]{0,5})\.jpeg")


@dataclass(frozen=True, slots=True)
class Archive:
    """Values recorded separately at the provider, including a strong ETag."""

    revision: str
    size: int
    etag: str

    def __post_init__(self) -> None:
        _source_url(self.revision)
        if not _valid_etag(self.etag) or type(self.size) is not int or not 1 <= self.size < 2**63:
            raise ValueError("Invalid archive identity")


@dataclass(frozen=True, slots=True)
class Member:
    """Ordered local extent and metadata from a previously checked directory."""

    archive: Archive
    name: str
    offset: int
    packed: int
    size: int
    crc32: int
    timestamp: int

    def __post_init__(self) -> None:
        if (type(self.archive) is not Archive or type(self.name) is not str
                or (self.name != _JSON and not _JPEG.fullmatch(self.name))):
            raise ValueError("Unexpected ShelfWise member")
        # A separate, fixed expansion allowance only for the documentary file.
        packed, size = (24, 224) if self.name == _JSON else (2, 2)
        if (any(type(x) is not int for x in (
                self.offset, self.packed, self.size, self.crc32, self.timestamp))
                or not 0 <= self.crc32 < 2**32 or not 0 <= self.timestamp < 2**32
                or not 0 < self.packed <= packed * _BLOCK or not 0 < self.size <= size * _BLOCK
                or self.offset < 0 or self.offset + self.transfer_bytes > self.archive.size):
            raise ValueError("Invalid BZIP2 member extent")

    @property
    def transfer_bytes(self) -> int:
        return _LOCAL.size + len(self.name) + self.packed

    @property
    def requests(self) -> int:
        return 1 + (self.packed + _BLOCK - 1) // _BLOCK


def _member(source: Archive, info: zipfile.ZipInfo) -> Member:
    # ZipFile has already resolved any ZIP64 offset. Only that one field
    # may use ZIP64 in this profile. Local sizes fit in 32 bits.
    extra = struct.pack("<HHQ", 1, 8, info.header_offset) if info.header_offset >= 0 else None
    if (info.extract_version != 46 or info.reserved or info.flag_bits
            or info.compress_type != zipfile.ZIP_BZIP2 or info.volume != 0
            or info.extra not in (b"", extra) or info.comment):
        raise ValueError("Unsupported ShelfWise ZIP profile")
    year, month, day, hour, minute, second = info.date_time
    stamp = ((year - 1980) << 25 | month << 21 | day << 16
             | hour << 11 | minute << 5 | second >> 1)
    return Member(source, info.filename, info.header_offset, info.compress_size,
                  info.file_size, info.CRC, stamp)


def inventory(source: Archive) -> dict[str, Member]:
    """Fetch the directory only. Check contiguous extents before selecting a row."""
    if type(source) is not Archive:
        raise ValueError("Missing archive identity")
    with shelfwise_reader(source.revision, source.size, source.etag) as reader:
        with zipfile.ZipFile(reader) as archive:
            members = {}
            end = 0
            for name, info in _entries(archive).items():
                item = _member(source, info)
                if item.offset != end:
                    raise ValueError("Noncontiguous member offsets")
                members[name] = item
                end += item.transfer_bytes
            if _JSON not in members or end != archive.start_dir:
                raise ValueError("Unexpected ShelfWise directory boundary or contents")
            return members


def _expand(
    reader: RangeReader, item: Member, output: BinaryIO, check: Callable[[], None],
) -> str:
    # ZipExtFile may trim output at the *declared* size. Require an actual
    # single end-of-stream there, including when a prefix has the expected CRC.
    name = item.name.encode("ascii")
    header = _LOCAL.pack(b"PK\x03\x04", 46, 0, zipfile.ZIP_BZIP2, item.timestamp,
                         item.crc32, item.packed, item.size, len(name), 0) + name
    reader.seek(item.offset)
    check()
    if reader.read(len(header)) != header:
        raise ValueError("Local ZIP header does not match the approved member")
    decoder = bz2.BZ2Decompressor()
    remaining = item.packed
    count = crc = 0
    digest = hashlib.sha256()
    while not decoder.eof:
        check()
        block = b""
        if decoder.needs_input:
            if not remaining:
                raise ValueError("Truncated BZIP2 stream")
            block = reader.read(min(_BLOCK, remaining))
            remaining -= len(block)
            check()
        try:
            chunk = decoder.decompress(block, max_length=min(_BLOCK, item.size - count + 1))
        except OSError:
            raise ValueError("Invalid BZIP2 stream") from None
        count += len(chunk)
        if (count > item.size or (decoder.eof and (remaining or decoder.unused_data))
                or (not chunk and not decoder.needs_input and not decoder.eof)):
            raise ValueError("Unexpected BZIP2 expansion or trailing bytes")
        if chunk:
            check()
            if output.write(chunk) != len(chunk):
                raise OSError("Incomplete temporary write")
            digest.update(chunk)
            crc = zlib.crc32(chunk, crc)
    if (count != item.size or crc != item.crc32
            or reader.tell() != item.offset + item.transfer_bytes
            or reader.requests != item.requests or reader.requested_bytes != item.transfer_bytes):
        raise ValueError("Member length, CRC or transfer mismatch")
    output.seek(0)
    return digest.hexdigest()


@contextmanager
def open_member(
    item: Member, *, current: Callable[[Member], bool], scratch: Path | None = None,
) -> Iterator[tuple[BinaryIO, str]]:
    """Yield the verified stream and its SHA-256, with no archive-derived paths.

    JPEGs stay in memory. JSON requires an explicit private temporary directory.
    The caller controls access, revocation during consumption and any retained
    copies. On context exit the temporary stream is closed, not securely erased.
    """
    if type(item) is not Member:
        raise ValueError("Expected an externally approved member")

    def check() -> None:
        if current(item) is not True:
            raise PermissionError("Member approval unavailable or withdrawn")

    check()
    if item.name == _JSON:
        if not isinstance(scratch, Path) or scratch.is_symlink() or not scratch.is_dir():
            raise ValueError("Supply a private temporary directory for the JSON")
        sink = tempfile.TemporaryFile(mode="w+b", dir=scratch)
    else:
        sink = io.BytesIO()
    with sink:
        source = item.archive
        with shelfwise_reader(
            source.revision, source.size, source.etag,
            budget=item.transfer_bytes, max_requests=item.requests,
        ) as reader:
            digest = _expand(reader, item, sink, check)
        check()
        yield sink, digest
