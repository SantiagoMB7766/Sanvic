from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
import sqlite3

import cv2
import pytest

from sanvic import coreml_detector, detection
from sanvic.detector_lifecycle import Authority, Candidate
from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import bottle
from test_visual_delivery import recorded
from tools.mvp16 import canonical, fingerprint
from tools.release_trace import DevLink, archive_trace, frame_receipt_trace
from tools.visual_delivery import frame_plan_digest, run_local_archive


def example(tmp_path, *, missing=False, converted=None):
    raw, profile, witness, _ = recorded(tmp_path, missing=missing)
    doc = json.loads(raw)
    doc["header"]["model"].update(model_sha256=detection.MODEL_SHA256, model_id=detection.MODEL_ID,
                                  recipe="c"*64, domain="d"*32, generation=3)
    if converted is not None:
        doc["header"]["model"].update(backend=coreml_detector.BACKEND, converted_sha256=converted)
    witness = replace(witness, header=fingerprint(doc["header"]))
    payload = canonical(doc).encode()
    link = DevLink("1"*40, "2"*64, detection.MODEL_SHA256, "3"*64,
                   "a"*40, "c"*64, sha256(payload).hexdigest(), "d"*32, converted)
    return link, dict(payload=payload, profile=profile, witness=witness, permitted=lambda _: True,
                      receipt=("delivery:" + witness.attempt, 3, link.payload_sha256))


def test_omissions_are_not_negative_observations(tmp_path):
    link, args = example(tmp_path, missing=True)
    result = archive_trace(link, approved_seal=link.seal, **args)
    assert (result["frames"], result["calls"], result["omitted"], result["empty"]) == (3, 1, 2, 1)
    assert result["final_evaluation"] is None


def test_converted_archive_needs_matching_conversion_and_all_calls(tmp_path):
    link, args = example(tmp_path, converted="e"*64)
    assert archive_trace(link, approved_seal=link.seal, **args)["calls"] == 3
    other = replace(link, converted_sha256="f"*64)
    with pytest.raises(ValueError, match="model"):
        archive_trace(other, approved_seal=other.seal, **args)
    incomplete = tmp_path / "incomplete"
    incomplete.mkdir()
    link, args = example(incomplete, converted="e"*64, missing=True)
    with pytest.raises(ValueError, match="Incomplete Core ML"):
        archive_trace(link, approved_seal=link.seal, **args)


def test_separate_inventory_and_delivery_authority(tmp_path):
    link, args = example(tmp_path)
    for field in ("upstream", "adapter_sha256", "license_sha256"):
        changed = replace(link, **{field: "f"*len(getattr(link, field))})
        with pytest.raises(ValueError, match="inventory"):
            archive_trace(changed, approved_seal=link.seal, **args)
    for change in (dict(revision="1"*40), dict(recipe="2"*64), dict(converted_sha256="b"*64),
                   dict(domain="1"*32)):
        other = replace(link, **change)
        with pytest.raises(ValueError, match="model"):
            archive_trace(other, approved_seal=other.seal, **args)
    key, generation, result = args["receipt"]
    for row in ((key, True, result), (key, generation+1, result), (key[9:], generation, result)):
        with pytest.raises(ValueError):
            archive_trace(link, approved_seal=link.seal, **dict(args, receipt=row))
    for checks in ([1], [True, False]):
        with pytest.raises(PermissionError):
            archive_trace(link, approved_seal=link.seal, **dict(args, permitted=lambda _: checks.pop(0)))


@pytest.fixture
def committed(tmp_path, monkeypatch):
    """Actual custody, observer and SQL writes. No model or external media."""
    _, profile = fixture(tmp_path)
    frames = [Frame(0, i*24) for i in range(3)]
    pixels = tuple(sha256(cv2.rotate(f.pixels, cv2.ROTATE_90_CLOCKWISE)).hexdigest() for f in frames)
    identity = dict(attempt="1"*64, revision="a"*40, decoder_version="fixture")
    plan = frame_plan_digest(profile, pixels, **identity)
    program = coreml_detector.Program("b"*64, "fixture", ())
    candidate = Candidate(detection.MODEL_ID, coreml=program, frame_plan=plan)
    owner = Authority(tmp_path / "log", tmp_path / "anchor", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=10)
    calls = iter([(bottle(0),), (), (bottle(0),)])
    seals = []

    def init(self, path, settings, program):
        self.settings, self._program, self.load_wall_seconds = settings, program, 0.

    monkeypatch.setattr(coreml_detector.CoreMLDetector, "__init__", init)
    monkeypatch.setattr(coreml_detector.CoreMLDetector, "detect", lambda *_: next(calls))
    monkeypatch.setattr(coreml_detector.CoreMLDetector, "recheck", lambda *_: None)
    threads, opencl = cv2.getNumThreads(), cv2.ocl.useOpenCL()
    try:
        assert run_local_archive(tmp_path, profile, owner, grant, candidate, tmp_path / "unused",
                                 opener(frames, []), **identity, permitted=lambda: True,
                                 witness_sink=seals.append, frame_pixels=pixels)
    finally:
        cv2.setNumThreads(threads)
        cv2.ocl.setUseOpenCL(opencl)
    assert owner.inspect() == grant
    with closing(sqlite3.connect(owner.journal)) as db:
        chain = json.loads(db.execute("SELECT body FROM authority").fetchone()[0])["chain"]
        rows = db.execute("SELECT r.attempt, generation, result, payload FROM receipts r "
                          "LEFT JOIN local_delivery USING(attempt) ORDER BY r.rowid").fetchall()
    link = DevLink("1"*40, "2"*64, grant.model, "3"*64, identity["revision"],
                   grant.recipe, rows[-1][2], grant.domain, program.sha256)
    return link, dict(approved_seal=link.seal, approved_plan=plan, anchored_chain=chain,
                      payload=rows[-1][3], receipt=rows[-1][:3], witness=seals[0], profile=profile,
                      permitted=lambda seal: seal == link.seal, journal=rows)


def test_individual_receipts_include_empty_observations(committed):
    link, args = committed
    trace = frame_receipt_trace(link, **args)
    assert trace["archive"]["empty"] == 1 and trace["archive"]["omitted"] == 0
    assert trace["receipts"] == 7 and trace["individual"] == 3
    assert trace["final_evaluation"] is None


def test_valid_final_receipt_cannot_mask_individual_discrepancies(committed):
    link, args = committed
    rows = args["journal"]
    key, gen, digest, body = rows[3]
    changed = canonical(dict(json.loads(body), ns=1)).encode()
    for row in [(key, gen, sha256(changed).hexdigest(), changed),
                (key, True, digest, body), (key, gen, digest, bytearray(body)),
                (key, gen, digest, None), (key, gen, digest, body+b" ")]:
        with pytest.raises(ValueError, match="receipt"):
            frame_receipt_trace(link, **dict(args, journal=[*rows[:3], row, *rows[4:]]))
    for journal in (rows[1:], rows[:-1], [*rows, None], [rows[1], rows[0], *rows[2:]],
                    [*rows[:2], *rows[:2], *rows[4:]]):
        with pytest.raises(ValueError):
            frame_receipt_trace(link, **dict(args, journal=journal))
    for key in ("approved_plan", "anchored_chain"):
        with pytest.raises(ValueError):
            frame_receipt_trace(link, **dict(args, **{key: "9"*64}))


def test_withdrawal_stops_consuming_rows_even_at_eof(committed):
    link, args = committed
    for limit in (1, 2, 6, 8):
        consumed = []

        def stream():
            for row in args["journal"]:
                consumed.append(row)
                yield row
            consumed.append("EOF")

        with pytest.raises(PermissionError):
            frame_receipt_trace(link, **dict(args, journal=stream(),
                                             permitted=lambda _: len(consumed) < limit))
        assert len(consumed) == limit
