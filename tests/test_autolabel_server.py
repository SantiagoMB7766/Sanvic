"""Loopback requests on drawings, with a second client and cancellation."""
from contextlib import contextmanager
from http.client import HTTPConnection
import os
from queue import Queue
import socket
import threading
import time
from urllib.parse import urlsplit

import pytest

from tools.autolabel import server
from tools.autolabel.campaign import encode, load_json
from tools.autolabel.review import ReviewBook
from test_autolabel_review import FixtureDetector, finish, new_campaign

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX-only local editor")
TAB = "a"*30


@contextmanager
def running(c, **kwargs):
    queue = Queue()
    errors = []

    def run():
        try:
            server.serve(c, int(time.time())+60, queue.put, **kwargs)
        except Exception as e:
            errors.append(e)
            queue.put(None)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    link = queue.get(timeout=6)
    if not link:
        raise errors[0]
    url = urlsplit(link)

    def request(msg=None, code=200, path=None, **headers):
        h = HTTPConnection("127.0.0.1", url.port, timeout=6)
        try:
            if msg is None:
                h.request("GET", path or "/", headers=headers)
            else:
                body = encode(msg) if isinstance(msg, dict) else msg
                head = {"Origin": "http://"+url.netloc, "X-Session": url.fragment,
                        "X-Tab": TAB, "Content-Type": "application/json"}
                h.request("POST", path or "/api", body, headers=head | headers)
            r = h.getresponse()
            data = r.read()
            assert r.status == code
            assert r.getheader("Cache-Control") == "no-store"
            assert "frame-ancestors 'none'" in r.getheader("Content-Security-Policy")
            assert r.getheader("Access-Control-Allow-Origin") is None
            assert r.getheader("Referrer-Policy") == "no-referrer"
            return load_json(data) if data and "json" in r.getheader("Content-Type") else data
        finally:
            h.close()
    try:
        yield request
    finally:
        if worker.is_alive() and not c.cancel.is_set():
            request(dict(op="quit"))
        worker.join(timeout=6)
        assert not worker.is_alive() and not errors


def setup(tmp_path):
    c = new_campaign(tmp_path)
    c.run(FixtureDetector, lambda *_: None)
    return c


def test_serve_numeric_loopback_without_host_lookup(tmp_path, monkeypatch):
    def unexpected(*args):
        raise AssertionError("Unexpected host name lookup")

    monkeypatch.setattr(socket, "getfqdn", unexpected)
    monkeypatch.setattr(socket, "gethostbyaddr", unexpected)
    with running(setup(tmp_path)) as api:
        assert b"SANVIC" in api()
        assert len(api(dict(op="status"))["items"]) == 3


def test_origin_token_tab_and_version(tmp_path):
    c = setup(tmp_path)
    with running(c) as api:
        assert b"SANVIC" in api()
        assert api(path="/app.js") and api(path="/style.css")
        for path in ("/campaign.json", "/../index.html", "/api", "/?key=value"):
            assert not api(path=path, code=404)
        for headers in ({"Host": "example.org"}, {"Origin": "https://example.org"},
                        {"X-Session": ""}, {"X-Tab": "1"}, {"X-Session": "invalid"}):
            assert "error" in api(dict(op="status"), code=403, **headers)
        assert "error" in api(b'{"op":"load","op":"status"}', code=400)
        assert "error" in api(b"{}", code=400, **{"Content-Type": "text/plain"})
        assert "error" in api(dict(op="photo", i=0), code=409)
        assert api(dict(op="status"))["last"] == 0
        assert api(dict(op="photo", i=1)) == c.photo(1)
        for op in ("status", "load", "photo", "quit", "hold"):
            assert "error" in api(dict(op=op, i=0), code=409, **{"X-Tab": "b"*30})
        assert "error" in api(dict(op="photo", i=True), code=400)
        row = api(dict(op="load", i=0))["row"]
        save = dict(op="save", i=0, row=finish(row), rev=0, active_ms=1, action="confirmar")
        assert api(save) == {"rev": 1}
        assert api(save) == {"rev": 1}  # identical replay after lost acknowledgement
        assert "error" in api(dict(save, action="otra"), code=409)
        assert "error" in api(dict(save, row=dict(row, note="otro")), code=409)
        assert "error" in api(dict(op="export"), code=409)
        assert api(dict(op="quit")) == {"ok": True}
    with running(new_campaign(tmp_path)) as api:
        assert api(dict(op="status"))["items"][0]["done"]
        assert api(dict(op="load", i=0))["row"] == row
        for i in [1, 2]:
            next_row = api(dict(op="load", i=i))["row"]
            assert api(dict(save, i=i, row=finish(next_row))) == {"rev": 1}
        assert api(dict(op="export")) == {"ok": True}
    assert ReviewBook(c).seal.is_file()


def test_hold_and_expiry(tmp_path):
    c = setup(tmp_path)
    with pytest.raises(PermissionError):
        server.serve(c, int(time.time())-1, lambda _: pytest.fail("Expired"))
    with running(c) as api:
        api(dict(op="status"))
        assert api(dict(op="hold", i=1))["ok"]
    with pytest.raises(PermissionError):
        c.photo(0)


def test_tab_lease_and_clock_rollback(tmp_path, monkeypatch):
    c = setup(tmp_path)
    session = server.Session(ReviewBook(c), int(time.time())+180)
    session.dispatch(TAB, dict(op="status"))
    session.last -= 15
    session.dispatch("b"*30, dict(op="status"))
    with pytest.raises(server.InvalidReview):
        session.dispatch(TAB, dict(op="quit"))
    monkeypatch.setattr(server.time, "time", lambda: session.start-10)
    with pytest.raises(PermissionError):
        session.dispatch("b"*30, dict(op="photo", i=0))


def test_expired_server_does_not_finish_pending_delivery(tmp_path):
    c = setup(tmp_path)
    b = ReviewBook(c)
    for i in range(3):
        b.save(i, 0, finish(b.load(i)["row"]), "ok", 1)
    b.export()
    b.seal.unlink()
    with pytest.raises(PermissionError):
        server.serve(c, int(time.time())-1, lambda _: pytest.fail("Expired"))
    assert not b.seal.exists()


def test_expiry_during_export(tmp_path, monkeypatch):
    c = setup(tmp_path)
    b = ReviewBook(c)
    for i in range(3):
        b.save(i, 0, finish(b.load(i)["row"]), "ok", 1)
    end = int(time.time())+60
    c.restrict_until(end)
    session = server.Session(b, end)
    session.dispatch(TAB, dict(op="status"))
    old_time = time.time
    monkeypatch.setattr(server.time, "time", lambda: end if b.delivery.exists() else old_time())
    with pytest.raises(PermissionError):
        session.dispatch(TAB, dict(op="export"))
    assert not session.exported and not b.seal.exists()


def test_error_retry_only_for_missing_position(tmp_path, monkeypatch):
    c = new_campaign(tmp_path)
    calls = []
    events = Queue()
    run = c.run

    def observe(*args, **kwargs):
        run(*args, **kwargs)
        events.put(threading.current_thread())

    class Detector(FixtureDetector):
        def predict(self, frame, pixels):
            i = int(frame[0, 0, 0])
            calls.append(i)
            if i == 1 and calls.count(i) == 1:
                raise RuntimeError("model stopped")
            return super().predict(frame, pixels)

    monkeypatch.setattr(c, "run", observe)
    with running(c, factory=Detector) as api:
        events.get(timeout=5).join(timeout=5)
        assert [x["state"] for x in api(dict(op="status"))["items"]] == ["ready", "error", "ready"]
        assert "error" in api(dict(op="retry", i=0), code=409)
        assert api(dict(op="retry", i=1))["ok"]
        events.get(timeout=5).join(timeout=5)
        assert all(x["state"] == "ready" for x in api(dict(op="status"))["items"])
        assert calls == [0, 1, 2, 1]


def test_inflight_frame_is_discarded_on_withdrawal(tmp_path):
    c = new_campaign(tmp_path)
    begun = threading.Event()
    proceed = threading.Event()

    class Paused(FixtureDetector):
        def predict(self, frame, pixels):
            result = super().predict(frame, pixels)
            begun.set()
            assert proceed.wait(5)
            return result

    with running(c, factory=Paused) as api:
        try:
            assert begun.wait(5)
            assert api(dict(op="status"))["items"][0]["state"] == "running"
            assert api(dict(op="hold", i=0))["ok"]
        finally:
            proceed.set()
    assert not list(tmp_path.glob("machine-*"))


def test_seal_readback_error_cannot_confirm_export(tmp_path, monkeypatch):
    from tools.autolabel import review
    c = setup(tmp_path)
    events = []
    read = review.read_file

    def interrupted(path, *args):
        if path.name == "review.sha256":
            raise OSError("read-back")
        return read(path, *args)

    with running(c, finished=lambda: events.append("exported")) as api:
        api(dict(op="status"))
        for i in range(3):
            row = finish(api(dict(op="load", i=i))["row"])
            api(dict(op="save", i=i, row=row, rev=0, active_ms=1, action="ok"))
        with monkeypatch.context() as m:
            m.setattr(review, "read_file", interrupted)
            assert "error" in api(dict(op="export"), code=503)
        api(dict(op="quit"))
    assert not events
    with pytest.raises(server.InvalidReview, match="verificó"):
        server.serve(new_campaign(tmp_path), int(time.time())+60, lambda _: pytest.fail("reopened"),
                     finished=lambda: events.append("verified"))
    assert events == ["verified"]
