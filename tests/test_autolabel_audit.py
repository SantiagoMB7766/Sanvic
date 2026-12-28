"""Verify sealed local histories without opening an editor, images or a draft."""
from hashlib import sha256
import os

import pytest

from tools.autolabel.audit import verify_archive
from tools.autolabel.campaign import digest, encode, read_record
from tools.autolabel.review import ReviewBook
from test_autolabel_review import FixtureDetector, finish, new_campaign

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX-only archive")


@pytest.fixture
def sealed(tmp_path):
    c = new_campaign(tmp_path)
    c.run(FixtureDetector, lambda *_: None)
    b = ReviewBook(c)
    for i in [2, 0, 1]:
        row = b.load(i)["row"]
        b.save(i, 0, row, "borrador", 1)
        b.save(i, 1, finish(row), "entrega", 2)
    b.export()
    data = b.delivery.read_bytes()
    return c.path, data, dict(gate=lambda: None, campaign_sha256=c.pin,
                              review_sha256=sha256(data).hexdigest())


def snapshot(folder):
    return {p.name: (p.stat().st_mtime_ns, sha256(p.read_bytes()).digest()) for p in folder.iterdir()}


def test_read_only_closed_generations(sealed):
    path, data, kw = sealed
    before = snapshot(path)
    assert verify_archive(path, **kw) == data
    with pytest.raises(ValueError):
        verify_archive(path, receipts=False, **kw)
    assert snapshot(path) == before
    for ack in path.glob("ack-*"):
        ack.unlink()
    before = snapshot(path)
    with pytest.raises(FileNotFoundError):
        verify_archive(path, **kw)
    assert verify_archive(path, receipts=False, **kw) == data
    assert snapshot(path) == before


@pytest.mark.parametrize("damage", ["extra", "ack", "seal", "review", "plan", "machine",
                                    "revision", "binding", "interrupted", "receipt", "active"])
def test_never_repairs_or_reseals(sealed, damage):
    folder, _, kw = sealed
    first = folder / "review-0001-00000001.json"
    if damage == "extra":
        (folder / "machine-0999.json").write_bytes(b"unexpected")
    elif damage == "ack":
        (folder / "ack-0001-00000002.sha256").write_bytes(b"0"*64)
    elif damage == "seal":
        (folder / "review.sha256").unlink()
    elif damage == "review":
        (folder / "review.json").write_bytes(b"{}")
    elif damage == "plan":
        kw["campaign_sha256"] = "0"*64
    elif damage == "machine":
        (folder / "machine-0000.json").unlink()
    elif damage == "revision":
        first.unlink()
    elif damage == "binding":
        kw["review_sha256"] = "0"*64
    elif damage == "interrupted":
        os.link(first, folder / f".partial-{first.name}-interrupted")
    elif damage == "receipt":
        (folder / "ack-0001-00000001.sha256").unlink()
    elif damage == "active":
        entry = read_record(first)
        entry["active_ms"] = 20
        first.write_bytes(encode(dict(sha256=digest(entry), data=entry)))
        (folder / "ack-0001-00000001.sha256").write_bytes(digest(entry).encode())
    before = snapshot(folder)
    with pytest.raises((ValueError, FileNotFoundError)):
        verify_archive(folder, **kw)
    assert snapshot(folder) == before


def test_requires_seal_before_opening_any_saved_row(tmp_path, monkeypatch):
    from tools.autolabel import audit
    c = new_campaign(tmp_path)
    c.run(FixtureDetector, lambda *_: None)
    b = ReviewBook(c)
    b.save(0, 0, b.load(0)["row"], "pendiente", 0)
    monkeypatch.setattr(audit, "read_record", lambda *a, **k: pytest.fail("read draft"))
    with pytest.raises(FileNotFoundError):
        verify_archive(c.path, campaign_sha256=c.pin, review_sha256="b"*64, gate=c.gate)


def test_stop_even_before_read_or_midway(sealed, monkeypatch):
    from tools.autolabel import audit
    folder, _, kw = sealed
    reads = []
    original = audit.read_record

    def watch(path, **kw):
        reads.append(path.name)
        if len(reads) == 3:
            (folder / "retencion.json").touch()
        return original(path, **kw)

    monkeypatch.setattr(audit, "read_record", watch)
    for _ in range(2):
        with pytest.raises(PermissionError):
            verify_archive(folder, **kw)
        assert len(reads) == 3
