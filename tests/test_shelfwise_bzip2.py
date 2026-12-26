import bz2
from dataclasses import replace
import hashlib
import io
from pathlib import Path
import random
import struct
import warnings
import zipfile
import zlib

import pytest

from tools import shelfwise_bzip2 as sw
from tools.shelfwise_range import RangeReader, read_member


def _zip(*items, method=zipfile.ZIP_BZIP2, zip64=False):
    dest = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(dest, "w", method) as output:
            for name, value in items:
                # Exercise a nonzero DOS time and date independently of the clock.
                info = zipfile.ZipInfo(name, (2026, 12, 26, 22, 38, 42))
                info.compress_type = method
                with output.open(info, "w", force_zip64=zip64) as member:
                    member.write(value)
    return dest.getvalue()


def _install(monkeypatch, data):
    source = sw.Archive("9" * 40, len(data), '"test"')
    calls = []

    def fetch(start, end):
        calls.append((start, end))
        return data[start:end + 1]

    def reader(revision, size, etag, **kw):
        assert sw.Archive(revision, size, etag) == source
        return RangeReader(size, fetch, **kw)

    monkeypatch.setattr(sw, "shelfwise_reader", reader)
    return source, calls


def _read(item, **kw):
    with sw.open_member(item, **{"current": lambda row: row == item, **kw}) as (stream, digest):
        raw = stream.read()
        assert hashlib.sha256(raw).hexdigest() == digest
    assert stream.closed
    return raw


def _profile(monkeypatch):
    data = _zip(("1.jpeg", b"sample"), ("annotations.json", b"[]"))
    source, calls = _install(monkeypatch, data)
    members = sw.inventory(source)
    calls.clear()
    return members, data, calls


def test_separate_inventory_and_reads_only_touch_one_member(monkeypatch, tmp_path):
    image = random.Random(26).randbytes(1024 * 1024 + 128)
    text = b'[{"id":42},' + b'{"id":43},' * 430000 + b'{"id":44}]'
    data = _zip(("0.jpeg", b"other"), ("annotations.json", text), ("12345.jpeg", image))
    source, calls = _install(monkeypatch, data)
    members = sw.inventory(source)
    with zipfile.ZipFile(io.BytesIO(data)) as reference:
        assert all(start >= reference.start_dir for start, _ in calls)
        assert list(members) == reference.namelist()
        for name, value in (("annotations.json", text), ("12345.jpeg", image)):
            calls.clear()
            item = members[name]
            assert _read(item, scratch=tmp_path) == reference.read(name) == value
            assert calls[0][0] == reference.getinfo(name).header_offset
            assert calls[-1][1] == item.offset + item.transfer_bytes - 1
            assert len(calls) == item.requests
            assert all(a[1] + 1 == b[0] for a, b in zip(calls, calls[1:]))
            assert max(end - start + 1 for start, end in calls) <= 1024**2
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="not eligible"):
        read_member(RangeReader(len(data), lambda a, b: data[a:b + 1]), "0.jpeg")


def test_zip64_directory_offsets(monkeypatch, tmp_path):
    # Force an offset into the ZIP64 extra field without large member sizes.
    prefix = random.Random(1).randbytes(96)
    with monkeypatch.context() as patch:
        patch.setattr(zipfile, "ZIP64_LIMIT", 250)
        raw = _zip(("77.jpeg", prefix), ("78.jpeg", prefix[::-1]), ("annotations.json", b"[]"))
    with zipfile.ZipFile(io.BytesIO(raw)) as oracle:
        last = oracle.getinfo("annotations.json")
        assert last.header_offset > 250 and len(last.extra) == 12
    source, _ = _install(monkeypatch, raw)
    members = sw.inventory(source)
    assert members["annotations.json"].offset == last.header_offset
    assert _read(members["annotations.json"], scratch=tmp_path) == b"[]"
    assert _read(members["77.jpeg"]) == prefix


def test_large_absolute_offset_uses_exact_extent(monkeypatch):
    rows, data, _ = _profile(monkeypatch)
    offset = 2**32 + 129
    member = rows["1.jpeg"]
    source = replace(member.archive, size=offset + len(data))
    item = replace(member, archive=source, offset=offset)
    calls = []

    def fetch(start, end):
        assert offset <= start <= end < offset + item.transfer_bytes
        calls.append((start, end))
        return data[start - offset:end - offset + 1]

    reader = RangeReader(source.size, fetch, budget=item.transfer_bytes, max_requests=item.requests)
    monkeypatch.setattr(sw, "shelfwise_reader", lambda *args, **kw: reader)
    assert _read(item) == b"sample"
    assert calls == [(offset, offset + 35), (offset + 36, offset + item.transfer_bytes - 1)]


def test_no_retry_after_transport_failure(monkeypatch):
    rows, data, _ = _profile(monkeypatch)
    item = rows["1.jpeg"]
    reader = RangeReader(len(data), lambda a, b: data[a:b + 1] if a == 0 else b"")
    monkeypatch.setattr(sw, "shelfwise_reader", lambda *args, **kw: reader)
    with pytest.raises(ValueError, match="incorrect length"):
        _read(item)
    assert reader.closed and reader.requests == 2 and reader.requested_bytes == item.transfer_bytes


@pytest.mark.parametrize("change", [
    {"size": True}, {"size": -1}, {"size": 2**63}, {"revision": "a" * 39},
    {"etag": 'W/"weak"'}, {"etag": "x"},
])
def test_archive_requires_identity(change):
    with pytest.raises(ValueError):
        replace(sw.Archive("a" * 40, 10000000, '"tag"'), **change)


@pytest.mark.parametrize("change", [
    {"offset": -1}, {"offset": False}, {"offset": 299999999}, {"size": 0},
    {"size": 2097153}, {"packed": 2097153}, {"packed": 0}, {"size": 2.0},
    {"name": "annotations.json", "size": 224 * 1024**2 + 1},
    {"name": "annotations.json", "packed": 24 * 1024**2 + 1},
    {"name": "../a.jpeg"}, {"name": "1.jpeg\x00"}, {"name": "00.jpeg"},
    {"name": "1.jpg"}, {"name": "1.jpeg/"}, {"name": "2.jpeg\n"},
    {"crc32": -1}, {"crc32": 2**32}, {"timestamp": None}, {"archive": None},
])
def test_bounds_before_transport(change):
    item = sw.Member(sw.Archive("a" * 40, 300000000, '"ok"'), "1.jpeg", 0, 5, 6, 7, 8)
    with pytest.raises(ValueError):
        replace(item, **change)


@pytest.mark.parametrize("profile", [
    "duplicate", "name", "missing", "extra", "method", "flags", "offset", "tail", "comment",
])
def test_fail_closed_on_unexpected_directory(profile, monkeypatch):
    items = [("1.jpeg", b"photo"), ("annotations.json", b"[]")]
    if profile == "duplicate":
        items.append(items[0])
    elif profile == "name":
        items.append(("../2.jpeg", b"*"))
    elif profile == "missing":
        items.pop()
    raw = bytearray(_zip(*items, zip64=profile == "extra",
                         method=zipfile.ZIP_STORED if profile == "method" else zipfile.ZIP_BZIP2))
    directory = raw.index(b"PK\x01\x02")
    if profile == "flags":
        raw[directory + 8] |= 8
    if profile == "offset":
        raw[directory + 42] += 1
    if profile == "tail":
        pos = raw.index(b"PK\x01\x02", directory + 1)
        raw[pos + 20] += 1
    if profile == "comment":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            row = archive.infolist()[0]
            row.comment = b"unexpected"
            with pytest.raises(ValueError):
                sw._member(sw.Archive("a" * 40, len(raw), '"tag"'), row)
        return
    source, _ = _install(monkeypatch, bytes(raw))
    with pytest.raises(ValueError):
        sw.inventory(source)


@pytest.mark.parametrize("at", [0, 4, 6, 8, 10, 14, 18, 22, 26, 28, 30])
def test_header_mismatch_does_not_read_payload(monkeypatch, at):
    members, raw, _ = _profile(monkeypatch)
    changed = bytearray(raw)
    changed[at] ^= 1
    _, calls = _install(monkeypatch, bytes(changed))
    with pytest.raises(ValueError, match="header"):
        _read(members["1.jpeg"])
    assert calls == [(0, 35)]


@pytest.mark.parametrize("problem", [
    "small", "large", "crc", "trailing", "second", "corrupt", "truncated", "header-only",
])
def test_integrity_including_false_declared_prefix(monkeypatch, problem):
    # Set the header and commitment to agree on a false prefix, or corrupt
    # just the stream. Neither the CRC nor the declared length suffices alone.
    value = b"x" * (1024**2 + 42)
    packed = bz2.compress(value)
    declared = value
    if problem == "small":
        declared = value[:10]
    if problem == "large":
        declared += b"!"
    if problem == "trailing":
        packed += b"!"
    if problem == "second":
        packed += bz2.compress(b"!")
    if problem == "corrupt":
        packed = b"z" + packed[1:]
    if problem == "truncated":
        packed = packed[:-2]
    if problem == "header-only":
        packed = packed[:2]
    crc = zlib.crc32(declared) ^ int(problem == "crc")
    header = struct.pack("<4s5H3I2H", b"PK\x03\x04", 46, 0, 12, 0, 0,
                         crc, len(packed), len(declared), 6, 0)
    source, _ = _install(monkeypatch, header + b"0.jpeg" + packed)
    item = sw.Member(source, "0.jpeg", 0, len(packed), len(declared), crc, 0)
    with pytest.raises(ValueError):
        _read(item)


def test_no_temporary_directory_no_json_request(monkeypatch):
    members, _, calls = _profile(monkeypatch)
    with pytest.raises(ValueError, match="directory"):
        _read(members["annotations.json"])
    assert not calls


@pytest.mark.parametrize("approval", [False, 1, None, "yes"])
def test_no_access_without_approval(monkeypatch, approval):
    members, _, calls = _profile(monkeypatch)
    with pytest.raises(PermissionError):
        _read(members["1.jpeg"], current=lambda _: approval)
    assert not calls


def test_every_guard_aborts_without_yielding_and_cleans_up(monkeypatch, tmp_path):
    source, calls = _install(monkeypatch, _zip(("annotations.json", b"y" * (3 * 1024**2))))
    item = sw.inventory(source)["annotations.json"]
    checks = []
    _read(item, current=lambda p: checks.append(p) is None, scratch=tmp_path)
    assert len(checks) >= 8 and all(p == item for p in checks)
    for stop in range(len(checks)):
        calls.clear()
        decisions = iter([True] * stop + [False])
        with pytest.raises(PermissionError):
            with sw.open_member(item, current=lambda _: next(decisions), scratch=tmp_path):
                pytest.fail("withdrawn member became visible")
        if stop < 2:
            assert not calls
        assert not list(tmp_path.iterdir())


def test_no_persistence_on_consumer_failure(monkeypatch, tmp_path: Path):
    members, _, _ = _profile(monkeypatch)
    with pytest.raises(RuntimeError, match="consumer"):
        with sw.open_member(members["annotations.json"], current=lambda _: True,
                            scratch=tmp_path) as (stream, _):
            assert stream.read() == b"[]"
            raise RuntimeError("consumer")
    assert stream.closed and not list(tmp_path.iterdir())
