import io
import random
import warnings
import zipfile

import pytest

from tools.shelfwise_range import (
    RangeReader, _fetch_range, _read_response, _trusted_url, inventory, read_member,
    shelfwise_reader,
)


def _zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, value in entries:
            z.writestr(name, value)
    return buf.getvalue()


def _reader(payload, **kwargs):
    requests = []

    def fetch(start, end):
        requests.append((start, end))
        return payload[start:end + 1]

    return RangeReader(len(payload), fetch, **kwargs), requests


def test_zip_index_and_one_member_without_full_transfer():
    rng = random.Random(26)
    payload = _zip([
        ("meta.json", b'{"ok":true}'),
        ("a.jpg", rng.randbytes(1024 * 1024)),
        ("b.jpg", rng.randbytes(1024 * 1024)),
    ])
    reader, requests = _reader(payload, budget=128 * 1024)
    entries = inventory(reader)
    assert [row["name"] for row in entries] == ["meta.json", "a.jpg", "b.jpg"]
    assert entries[1]["bytes"] == 1024 * 1024
    assert reader.requested_bytes < len(payload) // 10
    assert reader.requested_bytes == sum(end - start + 1 for start, end in requests)
    assert read_member(reader, "meta.json") == b'{"ok":true}'
    assert reader.requested_bytes < len(payload) // 10


def test_random_seek_read_against_bytesio():
    data = random.Random(27).randbytes(4096)
    reader, calls = _reader(data, budget=100_000, max_requests=256)
    oracle = io.BytesIO(data)
    rng = random.Random(28)
    for _ in range(200):
        pos = rng.randrange(0, 4200)
        size = rng.randrange(0, 100)
        assert reader.seek(pos) == oracle.seek(pos)
        assert reader.read(size) == oracle.read(size)
        assert reader.tell() == oracle.tell()
    assert reader.requests == len(calls)


def test_failed_transport_charged_and_budget_stops_before_fetch():
    calls = []

    def wrong(start, end):
        calls.append((start, end))
        return b""

    r = RangeReader(100, wrong, budget=4)
    with pytest.raises(ValueError, match="incorrect length"):
        r.read(4)
    assert r.tell() == 0
    assert r.requested_bytes == 4
    with pytest.raises(ValueError, match="budget"):
        r.read(1)
    assert calls == [(0, 3)]


def test_request_limit_and_eof():
    r, calls = _reader(b"abcdef", max_requests=1)
    assert r.seek(-2, io.SEEK_END) == 4
    assert r.read(8) == b"ef"
    assert r.read() == b""
    r.seek(0)
    with pytest.raises(ValueError, match="budget"):
        r.read(1)
    assert calls == [(4, 5)]


def test_large_range_rejected_before_fetch():
    r = RangeReader(11_400_000_000, lambda *_: pytest.fail("must not fetch"))
    with pytest.raises(ValueError, match="budget"):
        r.read()


def test_member_limits_and_duplicate_rejected():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        duplicate = _zip([("a", b"one"), ("a", b"two")])
    r, _ = _reader(duplicate)
    with pytest.raises(ValueError, match="duplicate"):
        inventory(r)
    r, _ = _reader(_zip([("a", b"12345")]))
    with pytest.raises(ValueError, match="eligible"):
        read_member(r, "a", max_bytes=4)
    with pytest.raises(ValueError, match="eligible"):
        read_member(r, "absent")


class _Response:
    def __init__(self, status=206, headers=None, payload=b"abc"):
        self.status = status
        self.headers = headers or {
            "Content-Range": "bytes 7-9/100", "Content-Length": "3", "ETag": '"abc"',
        }
        self.payload = payload
        self.read_calls = []
        self.closed = False

    def geturl(self):
        return "https://huggingface.co/a"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def read(self, count):
        self.read_calls.append(count)
        return self.payload[:count]


def test_exact_http_response():
    response = _Response()
    assert _read_response(response, 7, 9, 100, '"abc"') == b"abc"
    assert response.read_calls == [3]


@pytest.mark.parametrize("status, field, value", [
    (200, None, None), (416, None, None),
    (206, "Content-Range", "bytes 7-9/101"),
    (206, "Content-Range", "bytes 6-8/100"),
    (206, "Content-Length", "100"),
    (206, "ETag", '"different"'),
    (206, "ETag", None),
    (206, "Content-Encoding", "gzip"),
])
def test_bad_http_response_rejected_without_read(status, field, value):
    response = _Response(status)
    if field is not None:
        if value is None:
            del response.headers[field]
        else:
            response.headers[field] = value
    with pytest.raises(ValueError, match="pinned"):
        _read_response(response, 7, 9, 100, '"abc"')
    assert response.read_calls == []


def test_short_http_response():
    with pytest.raises(ValueError, match="Incomplete"):
        _read_response(_Response(payload=b"a"), 7, 9, 100, '"abc"')


@pytest.mark.parametrize("url", [
    "http://huggingface.co/a", "https://huggingface.co.evil.example/a",
    "https://evil.example/a", "https://me:secret@huggingface.co/a",
    "https://huggingface.co:444/a", "file:///tmp/archive.zip",
])
def test_endpoint_guard(url):
    with pytest.raises(ValueError):
        _trusted_url(url)


def test_pin_validation_without_network():
    _trusted_url("https://cas-bridge.xethub.hf.co/a")
    with pytest.raises(ValueError):
        shelfwise_reader("main", 100, '"abc"')
    with pytest.raises(ValueError):
        shelfwise_reader("a" * 40, 100, 'W/"abc"')
    with shelfwise_reader("a" * 40, 100, '"abc"') as reader:
        assert reader.requests == 0


def test_redirect_does_not_read_body_and_keeps_range():
    first = _Response(302, {"Location": "https://cas-bridge.xethub.hf.co/file"})
    second = _Response()

    class Opener:
        def open(self, request, timeout):
            assert request.get_header("Range") == "bytes=7-9"
            assert request.get_header("If-match") == '"abc"'
            return first if request.full_url == "https://huggingface.co/a" else second

    assert _fetch_range(Opener(), "https://huggingface.co/a", 7, 9, 100, '"abc"') == b"abc"
    assert first.read_calls == [] and first.closed and second.closed


def test_redirect_to_other_host_fails_without_read_or_second_request():
    response = _Response(302, {"Location": "https://evil.example/a"})
    calls = []

    class Opener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            return response

    with pytest.raises(ValueError, match="endpoint"):
        _fetch_range(Opener(), "https://huggingface.co/a", 7, 9, 100, '"abc"')
    assert calls == ["https://huggingface.co/a"]
    assert response.read_calls == [] and response.closed


def test_redirect_limit():
    calls = []
    response = _Response(302, {"Location": "/a"})

    class Opener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            return response

    with pytest.raises(ValueError, match="redirect limit"):
        _fetch_range(Opener(), "https://huggingface.co/a", 7, 9, 100, '"abc"')
    assert len(calls) == 5 and response.read_calls == []


def test_one_byte_probe_records_exact_size_and_validator():
    response = _Response(headers={
        "Content-Range": "bytes 0-0/11400000000",
        "Content-Length": "1", "ETag": '"abc"',
    }, payload=b"Z")

    class Opener:
        def open(self, request, timeout):
            assert request.get_header("Range") == "bytes=0-0"
            assert request.get_header("If-match") is None
            return response

    assert _fetch_range(Opener(), "https://huggingface.co/a", 0, 0, None, None) == {
        "archive_size": 11400000000, "etag": '"abc"',
    }
    assert response.read_calls == [1] and response.closed


@pytest.mark.parametrize("header, value", [
    ("Content-Range", "bytes 0-0/*"),
    ("Content-Range", "bytes 0-1/100"),
    ("ETag", 'W/"abc"'),
    ("Content-Length", "100"),
])
def test_probe_rejects_unverified_metadata_without_body(header, value):
    headers = {"Content-Range": "bytes 0-0/100", "Content-Length": "1", "ETag": '"abc"'}
    headers[header] = value
    response = _Response(headers=headers)

    class Opener:
        def open(self, request, timeout):
            return response

    with pytest.raises(ValueError):
        _fetch_range(Opener(), "https://huggingface.co/a", 0, 0, None, None)
    assert response.read_calls == [] and response.closed
