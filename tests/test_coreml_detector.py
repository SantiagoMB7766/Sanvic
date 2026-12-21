from contextlib import closing
from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from sanvic import coreml_detector as ml, detection, nanodet
from sanvic.detector_lifecycle import Authority, Candidate
from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import bottle
from tools.o03_media import drawn_bottle
from tools.visual_delivery import frame_plan_digest, run_local_archive, deliver_guarded


@pytest.fixture
def candidate():
    return Candidate(detection.MODEL_ID, coreml=ml.Program("a" * 64, platform.mac_ver()[0], ()))


def test_cpu_preimage_and_separate_grants(tmp_path, candidate):
    cpu = Candidate(detection.MODEL_ID)
    historical = ["offline-opencv-cpu/v1",
                  {"model_id": cpu.model_id, "settings": asdict(cpu.settings), "max_forward_ns": None},
                  cpu.model, cv2.__version__, np.__version__]
    raw = json.dumps(historical, sort_keys=True, separators=(",", ":")).encode()
    assert cpu.recipe == hashlib.sha256(raw).hexdigest()
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), cpu, expires_ns=10)
    for other in (candidate, replace(cpu, parallel_threads=8)):
        with pytest.raises(PermissionError), owner.load(grant, other, tmp_path / "absent"):
            pytest.fail("A CPU grant must not load this candidate")
    with pytest.raises(ValueError):
        replace(candidate, model_id=nanodet.MODEL_ID)
    with pytest.raises(ValueError):
        replace(cpu, frame_plan="a" * 64)
    with pytest.raises(ValueError):
        replace(candidate, parallel_threads=2)
    with pytest.raises(ValueError):
        replace(cpu, overlap=True)
    with pytest.raises(ValueError):
        replace(candidate, overlap=1)
    new = owner.grant(owner.drained(owner.stop(grant, "replaced")), candidate, expires_ns=10)
    with pytest.raises(PermissionError), owner.load(new, replace(candidate, overlap=True), tmp_path / "absent"):
        pytest.fail("A serial grant cannot authorize concurrent reads")
    changed = replace(candidate, coreml=replace(candidate.coreml, sha256="1" * 64))
    with pytest.raises(PermissionError), owner.load(new, changed, tmp_path / "absent"):
        pytest.fail("Unapproved conversion")
    with pytest.raises(ValueError), owner.load(new, candidate, tmp_path / "absent"):
        pytest.fail("Missing source")
    assert owner.inspect().reason == "degraded"


def test_tampered_package_rejected_before_native_load(monkeypatch, candidate):
    monkeypatch.setattr(detection, "_verified_model_bytes", lambda *args: b"verified")
    mil = ("cache/compiled_model.mlmodelc/model.mil", b"mil")
    approved = replace(candidate.coreml, sha256=ml._digest((mil, ("weight.bin", b"original"))))
    with monkeypatch.context() as patch:
        patch.setattr(ml, "_session", pytest.fail)
        for files in ((mil, ("weight.bin", b"changed")), (mil, mil), (),
                      (mil, ("../escape", b"")), (mil, ("/absolute", b"")), (("other", b"x"),)):
            with pytest.raises(ValueError, match="converted"):
                ml.CoreMLDetector(Path("model"), candidate.settings, replace(approved, files=files))
    monkeypatch.setattr(ml.platform, "machine", lambda: "x86_64")
    with pytest.raises(RuntimeError, match="Apple silicon"):
        ml.convert(Path("model"))


def test_provider_list_is_not_assignment(tmp_path, monkeypatch):
    options = SimpleNamespace(add_session_config_entry=lambda *args: None)
    session = SimpleNamespace(disable_fallback=lambda: None,
                              get_providers=lambda: [ml._ML, ml._CPU],
                              get_provider_graph_assignment_info=lambda: [])
    def create(*a, **k):
        assert k["enable_fallback"] is False
        return session

    rt = SimpleNamespace(SessionOptions=lambda: options, InferenceSession=create)
    monkeypatch.setattr(ml, "_runtime", lambda: rt)
    with pytest.raises(RuntimeError, match="partition"):
        ml._session(b"model", tmp_path)
    session.get_provider_graph_assignment_info = lambda: [
        SimpleNamespace(ep_name=ml._ML, get_nodes=lambda: [object()] * 271),
        SimpleNamespace(ep_name=ml._CPU, get_nodes=lambda: [SimpleNamespace(op_type="Conv")]),
    ]
    with pytest.raises(RuntimeError, match="partition"):
        ml._session(b"model", tmp_path)


def test_unavailable_before_load_and_bad_agenda(tmp_path, candidate, monkeypatch):
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=10)
    monkeypatch.setattr(ml.CoreMLDetector, "__init__", pytest.fail)
    with pytest.raises(PermissionError), owner.load(grant, candidate, tmp_path / "unused",
                                                   resources=lambda: False):
        pytest.fail("No resources")
    assert owner.inspect().reason == "degraded"
    _, profile = fixture(tmp_path)
    with pytest.raises(ValueError):
        frame_plan_digest(replace(profile, expected_ns=(0, 40_000_001, 80_000_000)),
                          ("a" * 64,) * 3, attempt="0" * 64, revision="a" * 40, decoder_version="fixture")


def test_coreml_verifies_entire_source_at_receipt(tmp_path):
    source = b"x" * (1024 * 1024) + b"yz"
    adapter = object.__new__(ml.CoreMLDetector)
    adapter._source = source
    path = tmp_path / "source"
    path.write_bytes(source)
    adapter.recheck(path)
    for changed in (source + b"z", source[:-1], source[:-2] + b"zz", b"b" + source[1:]):
        path.write_bytes(changed)
        with pytest.raises(ValueError):
            adapter.recheck(path)


@pytest.mark.parametrize("overlap,delivery", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("interrupt", ["active", "expire", "pixels", "plan", "withdraw", "invalid",
                                       "unseeded", "truncated", "staged", "none"])
def test_guarded_frame_commits(tmp_path, candidate, monkeypatch, interrupt, overlap, delivery):
    _, profile = fixture(tmp_path)
    now = [1]
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: now[0])
    frames = [Frame(4*i, 24*i) for i in range(3)]
    pixels = tuple(hashlib.sha256(cv2.rotate(f.pixels, cv2.ROTATE_90_CLOCKWISE)).hexdigest()
                   for f in frames)
    args = dict(attempt="3" * 64, revision="a" * 40, decoder_version="fixture")
    plan = frame_plan_digest(profile, pixels, **args)
    candidate = replace(candidate, frame_plan=plan, overlap=overlap, overlap_delivery=delivery)
    grant = owner.grant(owner.provision(), candidate, expires_ns=10)
    seals, staged = [], []

    def stage(raw):
        staged.append(raw)
        if interrupt == "staged":
            owner.stop(grant, "retired")

    def detect(self, frame):
        if interrupt == "active":
            owner.stop(grant, "retired")
        if interrupt == "expire":
            now[0] = 10
        if interrupt == "unseeded":
            return ()
        if interrupt == "invalid":
            return (replace(bottle(0), box_xyxy=(0., 0., 241., 180.)),)
        return (bottle(0),)

    def init(self, path, settings, program):
        self.settings, self._program, self.load_wall_seconds = settings, program, 0.

    monkeypatch.setattr(ml.CoreMLDetector, "__init__", init)
    monkeypatch.setattr(ml.CoreMLDetector, "detect", detect)
    monkeypatch.setattr(ml.CoreMLDetector, "recheck", lambda *args: None)
    if interrupt == "pixels":
        frames[1].pixels.fill(0)
    if interrupt == "truncated":
        frames.pop()
    if interrupt == "plan":
        args["attempt"] = "4" * 64
    if interrupt == "withdraw":
        publish = owner.publish

        def withdraw(*a, **k):
            owner.stop(grant, "retired")
            return publish(*a, **k)

        monkeypatch.setattr(owner, "publish", withdraw)
    threads = cv2.getNumThreads()
    opencl = cv2.ocl.useOpenCL()

    def run():
        return run_local_archive(tmp_path, profile, owner, grant, candidate, tmp_path / "model",
                                 opener(frames, []), **args, stage_private=stage, frame_pixels=pixels,
                                 permitted=lambda: True, witness_sink=seals.append)

    try:
        if interrupt == "none":
            assert run()
        elif interrupt in ("invalid", "unseeded", "truncated"):
            with pytest.raises(ValueError):
                run()
        else:
            with pytest.raises(PermissionError):
                run()
    finally:
        cv2.setNumThreads(threads)
        cv2.ocl.setUseOpenCL(opencl)
    reopened = Authority(owner.journal, tmp_path / "witness", now=lambda: now[0])
    reopened.inspect()
    if staged:
        def retry():
            return deliver_guarded(reopened, grant, candidate, staged[0], profile, seals[0],
                                   permitted=lambda: True)
        if interrupt == "staged":
            with pytest.raises(PermissionError):
                retry()
        else:
            assert retry() is False
    with closing(sqlite3.connect(owner.journal)) as db:
        count = db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
        assert count == {"active": 0, "expire": 0, "pixels": 2, "staged": 6, "none": 7, "plan": 0,
                         "withdraw": 1, "invalid": 1, "unseeded": 2, "truncated": 4}[interrupt]
        if count < 2:
            assert db.execute("SELECT 1 FROM sqlite_master WHERE name='local_delivery'").fetchone() is None
        else:
            docs = [json.loads(row[0]) for row in db.execute("SELECT payload FROM local_delivery ORDER BY rowid")]
            if interrupt == "none":
                assert docs.pop()["closure"]["physical"] == "abstain"
            assert len(docs) == count // 2
            for i, record in enumerate(docs):
                assert record["kind"] == "local-detections/v1" and record["plan"] == plan
                assert record["index"] == i and record["pixels"] == pixels[i]
                assert "closure" not in record and "hybrid" not in record


def test_opt_in_real_apple_worker(tmp_path):
    path = os.getenv("SANVIC_TEST_COREML")
    if not path:
        pytest.skip("Optional private Apple silicon test")
    program = ml.convert(Path(path))
    candidate = Candidate(detection.MODEL_ID, coreml=program)
    owner = Authority(tmp_path / "log", tmp_path / "witness", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=100)
    with owner.load(grant, candidate, Path(path)) as worker:
        assert not worker.detect(np.zeros((180, 240, 3), np.uint8))
        assert [x.class_id for x in worker.detect(drawn_bottle(0))] == [39]
        assert worker.metadata()["converted_sha256"] == program.sha256
    with pytest.raises(PermissionError):
        worker.metadata()
    assert owner.drained(owner.stop(grant, "retired")).phase == "idle"
