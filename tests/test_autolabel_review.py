"""Use generated pixels and fictitious proposals for application tests only."""
from copy import deepcopy
from hashlib import sha256
import os
import time

import cv2
import numpy as np
import pytest

from tools.autolabel.campaign import (
    Campaign, encode, exclusive, load_json, publish, read_record,
)
from tools.autolabel.review import InvalidReview, ReviewBook, initial, validate
from tools.autolabel.metrics import workload

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX-only local editor")


class FixtureDetector:
    def __init__(self, gate):
        self.gate = gate

    def predict(self, frame, pixels):
        self.gate()
        n = int(frame[0, 0, 0])
        return dict(pixels=pixels, ms=12, cpu_ms=8, passes=[], predictions=[
            dict(id=f"p-{n}-{j}", box=[5+j*20, 0, 20+j*20, 40], score=0.25,
                 model="YOLOX-S", method="Global", suspect=False, duplicates=[])
            for j in range(n)
        ])


def new_campaign(path, gate=lambda: None, prefix="fixture"):
    path = path.resolve()
    path.chmod(0o700)
    photos = []
    items = []
    for i, shape in enumerate(((45, 80, 3), (80, 45, 3), (40, 40, 3))):
        image = np.full(shape, i, np.uint8)
        ok, png = cv2.imencode(".png", image)
        assert ok
        pixels = sha256(image).hexdigest()
        photos.append(png.tobytes())
        items.append(dict(w=shape[1], h=shape[0], bgr=pixels, raw=pixels,
                          copy=sha256(png).hexdigest(), code="F", pts=i*10,
                          timebase="1/600", partition="train", group="fake",
                          source="b"*64))
    return Campaign(path, prefix, items, "a"*64, gate, photos.__getitem__)


@pytest.fixture
def ready(tmp_path):
    campaign = new_campaign(tmp_path)
    campaign.run(FixtureDetector, lambda *_: None)
    return campaign


def finish(row):
    for o in row["objects"]:
        o.update(status="accepted")
    row.update(swept=True, done=True, decision="Exhaustiva" if row["objects"] else "Sin botellas",
               occlusion="No", truncated="Sí", lighting="Mixta")
    return row


def test_starts_empty_and_recovers_exactly(ready):
    book = ReviewBook(ready)
    s = book.status(int(time.time()+60))
    assert [r["remaining"] for r in s["items"]] == [0, 1, 2]
    assert not any(r["done"] for r in s["items"])
    row = book.load(1)["row"]
    row["objects"][0].update(box=[0, 1, 16, 79], status="corrected")
    assert book.save(1, 0, row, "mover", 200) == {"rev": 1}
    row["note"] = "sin guardar"
    saved = ReviewBook(new_campaign(ready.path)).load(1)
    assert saved["row"]["note"] == ""
    assert saved["predictions"][0]["box"] == [5, 0, 20, 40]
    assert saved["row"]["objects"][0]["box"] == [0, 1, 16, 79]
    with pytest.raises(InvalidReview):
        book.save(1, 0, row, "otra pestaña", 0)
    with pytest.raises(InvalidReview):
        book.export()
    assert not book.delivery.exists()


def test_concurrent_writer_and_wrong_batch(ready):
    a, b = ReviewBook(ready), ReviewBook(ready)
    msg = a.load(1)
    a.save(1, 0, msg["row"], "a", 0)
    with pytest.raises(FileExistsError):
        b.save(1, 0, msg["row"], "b", 0)
    with pytest.raises(ValueError):
        new_campaign(ready.path, prefix="wrong")
    with exclusive(ready.path / ".editor.lock"), pytest.raises(BlockingIOError):
        with exclusive(ready.path / ".editor.lock"):
            pytest.fail("Second writer admitted")
    assert ReviewBook(ready).load(1)["rev"] == 1


@pytest.mark.parametrize("change", ["drop", "negative", "skip", "duplicate", "unknown", "badbox",
                                    "rejected", "wrongclass", "status", "empty", "manual", "note"])
def test_no_implicit_human_truth(ready, change):
    b = ReviewBook(ready)
    row = finish(b.load(2)["row"])
    obj = row["objects"][0]
    if change == "drop":
        row["objects"].pop()
    if change == "negative":
        row["decision"] = "Sin botellas"
    if change == "skip":
        row["swept"] = False
    if change == "duplicate":
        row["objects"].append({**obj, "id": "m-1", "status": "manual"})
    if change == "unknown":
        obj.update(status="ignored", reason="clase")
    if change == "badbox":
        obj["box"][0] = False
    if change == "rejected":
        obj["status"] = "rejected"
    if change == "wrongclass":
        obj["category"] = "other"
    if change == "status":
        obj["status"] = "pending"
    if change == "empty":
        obj["box"][2] = obj["box"][0]
    if change == "manual":
        obj["status"] = "manual"
    if change == "note":
        row["note"] = "a"*251
    with pytest.raises(InvalidReview):
        b.save(2, 0, row, "confirmar", 40)
    assert b.load(2)["rev"] == 0


def test_gap_and_assisted_delivery(ready):
    b = ReviewBook(ready)
    for i in range(3):
        row = finish(b.load(i)["row"])
        if i == 2:
            row.update(decision="Parcial", note="región no resoluble", swept=False)
            row["objects"][0].update(status="doubt", reason="reflejo")
            row["objects"][1].update(status="ignored", note="borroso")
        b.save(i, 0, row, "confirmar", 1500)
    b.export()
    data = b.delivery.read_bytes()
    assert b.seal.read_text().strip() == sha256(data).hexdigest()
    doc = load_json(data)
    assert doc["assisted"] is True and doc["adjudication"] is None
    assert doc["items"][2]["row"]["decision"] == "Parcial"
    assert doc["items"][0]["row"]["objects"] == []
    with pytest.raises(InvalidReview):
        b.export()
    with pytest.raises(InvalidReview):
        b.save(1, 1, row, "edición tardía", 0)
    b.seal.unlink()  # simulated crash between exclusive writes
    restored = ReviewBook(ready)
    assert restored.seal.read_text().strip() == sha256(data).hexdigest()
    b.delivery.write_bytes(b"{}")
    with pytest.raises(ValueError):
        ReviewBook(ready)


@pytest.mark.parametrize("path", ["review-0001-00000001.json", "machine-0001.json", "campaign.json"])
def test_corrupt_history_is_not_reset(ready, path):
    b = ReviewBook(ready)
    for rev in range(2):
        b.save(1, rev, b.load(1)["row"], "nota", 5)
    (ready.path / path).write_bytes(b"broken")
    with pytest.raises(ValueError):
        ReviewBook(ready)
    assert (ready.path / path).read_bytes() == b"broken"


def test_revoked_before_commit_and_recovery(tmp_path):
    def revoked():
        raise PermissionError
    c = new_campaign(tmp_path)
    c.run(FixtureDetector, lambda *_: None, first_only=True)
    b = ReviewBook(c)
    row = finish(b.load(0)["row"])
    c.gate = revoked
    for f in (lambda: b.save(0, 0, row, "confirmar", 10), lambda: c.photo(0),
              lambda: b.load(0), lambda: b.status(0), b.export):
        with pytest.raises(PermissionError):
            f()
    c = new_campaign(tmp_path)
    assert ReviewBook(c).load(0)["rev"] == 0
    ReviewBook(c).hold(0)
    with pytest.raises(PermissionError):
        c.photo(0)
    assert read_record(c.path / "retencion.json")["pts"] == 0


def test_queue_resumes_missing_only_and_cancellation(tmp_path):
    c = new_campaign(tmp_path)

    class Broken(FixtureDetector):
        def predict(self, frame, pixels):
            if frame[0, 0, 0] == 1:
                raise RuntimeError
            return super().predict(frame, pixels)

    c.run(Broken, lambda *_: None)
    assert [c.status(i) for i in range(3)] == ["ready", "error", "ready"]
    b = ReviewBook(c)
    b.save(0, 0, b.load(0)["row"], "incompleta", 10)
    c.cancel.set()
    c.run(FixtureDetector, lambda *_: pytest.fail("resumed without permission"))
    c = new_campaign(tmp_path)
    reports = []
    c.run(FixtureDetector, lambda i, _: reports.append(i))
    assert reports == [1] and ReviewBook(c).load(0)["rev"] == 1
    c.run(lambda _: pytest.fail("unnecessary load"), lambda *_: pytest.fail("duplicated"))
    (tmp_path / "machine-0000.json").unlink()
    with pytest.raises(ValueError):
        c.run(FixtureDetector, lambda *_: None)


def test_source_and_image_integrity(tmp_path):
    c = new_campaign(tmp_path)
    for i in (-1, 3, False):
        with pytest.raises(ValueError):
            c.photo(i)
    with pytest.raises(ValueError):
        Campaign(tmp_path, "fixture", [dict(c.items[0], partition="validation")],
                 "a"*64, lambda: None, c.photo)
    c._photo = lambda i: b"bad"
    with pytest.raises(ValueError):
        c.frame(0)
    with pytest.raises(ValueError):
        load_json(b'{"op":"a","op":"b"}')


def test_atomic_write_interruption(tmp_path):
    p = tmp_path.resolve() / "data"
    p.parent.chmod(0o700)

    def deny():
        if list(p.parent.glob(".partial-*")):
            raise PermissionError
    with pytest.raises(PermissionError):
        publish(p, b"private", deny)
    assert not p.exists() and not list(p.parent.glob(".partial-*"))
    p.symlink_to(tmp_path / "missing")
    with pytest.raises(FileExistsError):
        publish(p, b"new", lambda: None)


def test_zero_proposals_never_implies_empty(ready):
    image = ready.item(0)
    row = finish(initial([]))
    row.update(swept=False)
    with pytest.raises(InvalidReview):
        validate(row, [], image)
    manual = dict(id="m-01", box=[0, 0, 80, 45], category="bottle", status="manual",
                  reason="", note="visible")
    row.update(decision="Exhaustiva", swept=True, objects=[manual])
    validate(deepcopy(row), [], image)
    assert load_json(encode(row)) == row


def test_workload_after_export_only(ready):
    b = ReviewBook(ready)
    for i in range(3):
        row = finish(b.load(i)["row"])
        if i == 2:
            row["objects"][0].update(box=[1, 0, 20, 40], status="corrected")
            row["objects"][1].update(status="rejected", reason="otra clase", category="other")
            row["objects"].append(dict(id="m-99", box=[25, 4, 39, 20], status="manual",
                                       category="bottle", note="", reason=""))
        b.save(i, 0, row, "confirmar", 400)
    b.export()
    data = b.delivery.read_bytes()
    seal = b.seal.read_text().strip()
    report = workload(data, seal, gate=ready.gate)
    for status in ("corrected", "accepted", "rejected"):
        assert report["proposal_fractions"][status] == 1/3
    assert report["manual_fraction"] == 1/3
    assert report["estimated_active_ms_per_object"] == 400
    assert report["manual_saving"] is report["independent_accuracy"] is None
    assert report["by_condition"]["method:global"]["rejected"] == 1
    with pytest.raises(ValueError):
        workload(data, "0"*64, gate=ready.gate)
    with pytest.raises(PermissionError):
        workload(data, seal, gate=lambda: (_ for _ in ()).throw(PermissionError))
