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
from tools.autolabel.proposals import Engine
from sanvic.detection import Detection

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX-only local editor")


class FixtureDetector(Engine):
    def __init__(self, gate):
        self.gate = gate
        self.detectors = {"YOLOX-S": self, "NanoDet": self}

    def detect(self, frame):
        return tuple(Detection(39, "bottle", .25, (5+j*20, 0, 20+j*20, 40))
                     for j in range(int(frame[0, 0, 0])))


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


def test_missing_last_acknowledged_revision_never_rolls_back(ready):
    b = ReviewBook(ready)
    for i in range(3):
        b.save(i, 0, finish(b.load(i)["row"]), "uno", 20)
    row = b.load(2)["row"]
    row["objects"][0].update(status="corrected", box=[2, 0, 20, 40])
    b.save(2, 1, row, "dos", 40)
    b._path(2, 2).unlink()
    for action in (b.export, b.export, lambda: ReviewBook(ready)):
        with pytest.raises(ValueError):
            action()
    assert not b.delivery.exists() and not b.seal.exists()


def test_crash_before_ack_and_corrupt_pending_export(ready):
    b = ReviewBook(ready)
    for i in range(3):
        b.save(i, 0, finish(b.load(i)["row"]), "uno", 20)
    b._ack(2, 1).unlink()
    restored = ReviewBook(ready)
    assert restored.load(2)["rev"] == 1 and restored._ack(2, 1).exists()
    restored.export()
    restored.seal.unlink()
    data = load_json(restored.delivery.read_bytes())
    data["items"][0]["row"]["done"] = 1  # 1 == True in Python, distinct in JSON
    restored.delivery.write_bytes(encode(data))
    with pytest.raises(ValueError):
        ReviewBook(ready)
    assert not restored.seal.exists()


def test_only_recognized_interrupted_links_are_recovered(ready):
    p = ready.path / "machine-0002.json"
    temp = ready.path / (".partial-"+p.name+"-tmp")
    os.link(p, temp)
    assert read_record(p)["index"] == 2 and not temp.exists()
    outsider = ready.path / "unrelated"
    os.link(p, outsider)
    with pytest.raises(ValueError):
        read_record(p)
    assert outsider.is_file()


def test_reconcile_failed_readback_without_double_count(ready, monkeypatch):
    from tools.autolabel import campaign
    b = ReviewBook(ready)
    row = b.load(0)["row"]
    original = campaign.read_file

    def fail(path, *args, **kwargs):
        if path.name.startswith("review-"):
            raise OSError("interrupted read-back")
        return original(path, *args, **kwargs)
    with monkeypatch.context() as m:
        m.setattr(campaign, "read_file", fail)
        with pytest.raises(OSError):
            b.save(0, 0, row, "uno", 12)
    with pytest.raises(FileExistsError):
        b.save(0, 0, row, "otro", 8)
    for _ in range(2):
        assert b.save(0, 0, row, "uno", 12) == {"rev": 1}
    assert ReviewBook(ready).status(100)["items"][0]["active_ms"] == 12


def test_detached_image_metadata_and_hold_observed_across_process_owners(ready):
    a = ready.item(0)
    a["code"] = "elsewhere"
    ready.items[0]["code"] = "tampered"
    assert ready.item(0)["code"] == "F"
    second = new_campaign(ready.path)
    ReviewBook(second).hold(2)
    with pytest.raises(PermissionError):
        ready.prediction(1)
    with pytest.raises(PermissionError):
        ready.status(1)


def test_invalid_engine_result_never_ready(tmp_path):
    class Broken(FixtureDetector):
        def predict(self, frame, pixels):
            value = super().predict(frame, pixels)
            del value["cpu_ms"]
            return value
    c = new_campaign(tmp_path)
    with pytest.raises(ValueError):
        c.run(Broken, lambda *_: pytest.fail("invalid report"))
    assert c.prediction(0) is None


def test_preflight_exact_bytes_and_drafts_remain_recoverable(ready, monkeypatch):
    from tools.autolabel import review
    book = ReviewBook(ready)
    for i in range(2):
        book.save(i, 0, finish(book.load(i)["row"]), "cerrar", 40)
    row = book.load(2)["row"]
    row["note"] = "Prueba de bytes reales: botellín, “a” y 😀"
    with monkeypatch.context() as m:
        m.setattr(review, "MAX_EXPORT", book.status(0)["export_bytes"])
        book.save(2, 0, row, "borrador", 1)
        with pytest.raises(InvalidReview, match="16 MiB"):
            book.save(2, 1, finish(deepcopy(row)), "exceso", 40)
        assert ReviewBook(ready).load(2)["row"] == row
        assert not book.delivery.exists()
    book.save(2, 1, finish(row), "cerrar", 40)
    size = book.status(0)["export_bytes"]
    assert size == ReviewBook(ready).status(0)["export_bytes"]
    monkeypatch.setattr(review, "MAX_EXPORT", size)
    book.export()
    assert len(book.delivery.read_bytes()) == size


@pytest.mark.parametrize("change", ["pass", "model", "tag", "seam", "raw", "local", "crop",
                                    "identity", "missing", "extra", "suspect", "count", "clock"])
def test_prediction_replay_rejects_resealed_inconsistencies(ready, change):
    from tools.autolabel.campaign import check_prediction
    machine = ready.prediction(2)
    a, b = machine["predictions"]
    alt, = a["duplicates"]
    if change == "pass":
        alt["pass"] = 0
    elif change == "tag":
        a["method"] = "Recorte 9"
    elif change == "model":
        alt["model"] = "YOLOX-S"
    elif change == "seam":
        b["seam"] = True
    elif change == "raw":
        alt["raw"][0] += .2
    elif change == "local":
        a["local"][1] = -1
    elif change == "crop":
        machine["passes"][1]["crop"][-1] += 1
    elif change == "identity":
        alt["id"] = a["id"]
    elif change == "missing":
        a["duplicates"].clear()
    elif change == "extra":
        machine["passes"].append(machine["passes"][1])
    elif change == "suspect":
        b["suspect"] = 0
    elif change == "count":
        machine["passes"][1]["count"] = 1
    elif change == "clock":
        machine["passes"][0]["ms"] = -1
    with pytest.raises(ValueError):
        check_prediction(ready.pin, 2, machine, ready.item(2))


def test_mixed_timebases_and_unbound_history_stop_recovery(ready):
    from tools.autolabel.campaign import check_items
    items = list(ready.items)
    items[0]["timebase"] = "2/1200"
    with pytest.raises(ValueError):
        check_items(items)
    (ready.path / "ack-0003-00000001.sha256").write_text("extra")
    with pytest.raises(ValueError, match="Unbound journal"):
        ReviewBook(ready)
