"""Explicit, budgeted access to the public ShelfWise ZIP; no automatic download.

The operator supplies the independently recorded full revision, length and
strong ETag. Partial reads cannot verify a whole-archive SHA-256 or rights.
The module is not part of the production runtime.
"""

import argparse
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import (
    HTTPRedirectHandler, ProxyHandler, Request, build_opener,
)
import zipfile


_MIB = 1024 * 1024
_MAX_RANGE = 16 * _MIB
_MAX_TOTAL = 128 * _MIB
_MAX_REQUESTS = 256
_MAX_ENTRIES = 100_000
_REVISION = re.compile(r"[0-9a-f]{40}")
_ETAG = re.compile(r'"[!-!#-~]+"')
_ROOT = "https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL"


class RangeReader(io.RawIOBase):
    """Seekable bytes over a caller-supplied inclusive-range transport."""

    def __init__(self, size, fetch, *, budget=32 * _MIB, max_requests=128):
        super().__init__()
        if (type(size) is not int or not 1 <= size < 2**63
                or type(budget) is not int or not 1 <= budget <= _MAX_TOTAL
                or type(max_requests) is not int or not 1 <= max_requests <= _MAX_REQUESTS
                or not callable(fetch)):
            raise ValueError("Invalid archive or transfer budget")
        self.size = size
        self.fetch = fetch
        self.budget = budget
        self.max_requests = max_requests
        self.position = 0
        self.requested_bytes = 0
        self.requests = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        self._checkClosed()
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        self._checkClosed()
        if type(offset) is not int or type(whence) is not int:
            raise ValueError("Expected integer seek")
        if whence == io.SEEK_SET:
            pos = offset
        elif whence == io.SEEK_CUR:
            pos = self.position + offset
        elif whence == io.SEEK_END:
            pos = self.size + offset
        else:
            raise ValueError("Invalid seek origin")
        if not 0 <= pos < 2**63:
            raise ValueError("Seek outside supported offsets")
        self.position = pos
        return pos

    def read(self, size=-1):
        self._checkClosed()
        if type(size) is not int or size < -1:
            raise ValueError("Invalid read size")
        remaining = max(0, self.size - self.position)
        count = remaining if size == -1 else min(size, remaining)
        if count == 0:
            return b""
        if (count > _MAX_RANGE or self.requested_bytes + count > self.budget
                or self.requests >= self.max_requests):
            raise ValueError("Archive transfer budget exceeded")
        start = self.position
        # Reserve even failed attempts; never retry implicitly.
        self.requested_bytes += count
        self.requests += 1
        data = self.fetch(start, start + count - 1)
        if type(data) is not bytes or len(data) != count:
            raise ValueError("Range transport returned incorrect length")
        self.position += count
        return data


def _trusted_url(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if (parsed.scheme != "https" or parsed.username is not None
            or parsed.password is not None or parsed.port not in (None, 443)
            or not (host == "huggingface.co" or host.endswith(".huggingface.co")
                    or host == "hf.co" or host.endswith(".hf.co"))):
        raise ValueError("Unapproved archive endpoint")


class _NoRedirect(HTTPRedirectHandler):
    # The standard redirect handler drains the response body. Return the
    # redirect unread instead; the bounded caller closes it before following.
    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _valid_etag(value):
    return isinstance(value, str) and len(value) <= 256 and bool(_ETAG.fullmatch(value))


def _fetch_range(opener, url, start, end, size, etag):
    probe = size is None and etag is None
    if probe and (start, end) != (0, 0):
        raise ValueError("Metadata probe must request exactly one byte")
    for hop in range(5):
        _trusted_url(url)
        headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
        if not probe:
            headers["If-Match"] = etag
        req = Request(url, headers=headers)
        try:
            response = opener.open(req, timeout=20)
        except URLError as exc:
            # Do not expose a CDN's signed redirect URL in the traceback.
            if hasattr(exc, "close"):
                exc.close()
            raise ValueError("Archive range request failed") from None
        with response:
            _trusted_url(response.geturl())
            if response.status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if hop == 4 or not location:
                    raise ValueError("Archive redirect limit or missing location")
                url = urljoin(url, location)
                continue
            if probe:
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes 0-0/([1-9][0-9]{0,18})", content_range)
                tag = response.headers.get("ETag")
                if not match or not _valid_etag(tag):
                    raise ValueError("Missing strong validator or exact archive size")
                length = int(match.group(1))
                if not 1 <= length < 2**63:
                    raise ValueError("Unsupported archive size")
                _read_response(response, 0, 0, length, tag)
                return {"archive_size": length, "etag": tag}
            return _read_response(response, start, end, size, etag)
    raise AssertionError("Unreachable redirect state")


def _read_response(response, start, end, size, etag):
    count = end - start + 1
    if (response.status != 206
            or response.headers.get("Content-Range") != f"bytes {start}-{end}/{size}"
            or response.headers.get("Content-Length") != str(count)
            or response.headers.get("ETag") != etag
            or response.headers.get("Content-Encoding", "identity") != "identity"):
        raise ValueError("Range response does not match pinned object")
    data = response.read(count)
    if type(data) is not bytes or len(data) != count:
        raise ValueError("Incomplete HTTP range")
    return data


def _source_url(revision):
    if not isinstance(revision, str) or not _REVISION.fullmatch(revision):
        raise ValueError("Expected full source revision")
    return f"{_ROOT}/resolve/{revision}/SKUs_on_shelves_PL.zip"


def probe_shelfwise(revision):
    """Read one byte to record the provider's size and validator; not a full hash."""
    url = _source_url(revision)
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    return {"revision": revision, **_fetch_range(opener, url, 0, 0, None, None)}


def shelfwise_reader(revision, size, etag, *, budget=32 * _MIB, max_requests=128):
    """No credentials, redirects outside approved HTTPS hosts or 200 fallback."""
    if not _valid_etag(etag):
        raise ValueError("Expected quoted strong ETag")
    url = _source_url(revision)
    opener = build_opener(ProxyHandler({}), _NoRedirect())

    def fetch(start, end):
        return _fetch_range(opener, url, start, end, size, etag)

    return RangeReader(size, fetch, budget=budget, max_requests=max_requests)


def _entries(archive):
    entries = archive.infolist()
    if len(entries) > _MAX_ENTRIES:
        raise ValueError("Archive entry budget exceeded")
    by_name = {}
    for entry in entries:
        name = entry.filename
        if (name != entry.orig_filename or len(name.encode("utf-8")) > 1024
                or not name or name in by_name):
            raise ValueError("Invalid or duplicate archive member")
        by_name[name] = entry
    return by_name


def inventory(reader):
    """Metadata only; no member contents or filesystem extraction."""
    with zipfile.ZipFile(reader) as archive:
        return [
            {"name": name, "bytes": info.file_size, "compressed_bytes": info.compress_size,
             "directory": info.is_dir()}
            for name, info in _entries(archive).items()
        ]


def read_member(reader, name, *, max_bytes=_MAX_RANGE):
    """Return one exact member with ZIP CRC checked; no path extraction."""
    if (not isinstance(name, str) or not name or type(max_bytes) is not int
            or not 1 <= max_bytes <= _MAX_RANGE):
        raise ValueError("Invalid member or size limit")
    with zipfile.ZipFile(reader) as archive:
        entry = _entries(archive).get(name)
        if (entry is None or entry.is_dir() or entry.flag_bits & 1
                or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or not 0 <= entry.file_size <= max_bytes
                or not 0 <= entry.compress_size <= _MAX_RANGE):
            raise ValueError("Member not eligible for bounded read")
        with archive.open(entry) as stream:
            data = stream.read(max_bytes + 1)
            if len(data) != entry.file_size or stream.read(1):
                raise ValueError("Unexpected member length")
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--size", type=int)
    parser.add_argument("--etag")
    parser.add_argument("--probe", action="store_true", help="Record a one-byte metadata probe")
    parser.add_argument("--budget", type=int, default=32 * _MIB)
    parser.add_argument("--max-requests", type=int, default=128)
    parser.add_argument("--member", help="Exact member name; separate approval required for images")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Output must be new")
    if args.probe:
        if args.member is not None or args.size is not None or args.etag is not None:
            parser.error("Probe is a separate operation")
        result = probe_shelfwise(args.revision)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output)
            output.write("\n")
        return
    if args.size is None or args.etag is None:
        parser.error("Supply exact size and ETag from the separate metadata record")
    with shelfwise_reader(args.revision, args.size, args.etag,
                          budget=args.budget, max_requests=args.max_requests) as reader:
        if args.member is None:
            payload = json.dumps({
                "revision": args.revision, "archive_size": args.size,
                "etag": args.etag, "entries": inventory(reader),
                "requested_bytes": reader.requested_bytes, "requests": reader.requests,
            }, ensure_ascii=True).encode("utf-8") + b"\n"
        else:
            payload = read_member(reader, args.member)
        with args.output.open("xb") as output:
            output.write(payload)
        print(json.dumps({"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                          "requested_bytes": reader.requested_bytes, "requests": reader.requests}))


if __name__ == "__main__":
    main()
