"""Single-process CPU capture with generated images and simulated authority."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from test_bottle_handoff import generate
from tools import bottle_handoff as hand
from tools import bottle_production as prod


def _bytes(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(p):
    return sha256(p.read_bytes()).hexdigest()


def _lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


@pytest.fixture
def request_data(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    generate(root)
    m = root/"prepared"
    corpus = hand.Corpus("validation", m/"manifest.jsonl", m/"media-index.jsonl",
                         m/"provenance.jsonl", root/"references")
    (root/"generated.onnx").write_bytes(b"fixture")
    monkeypatch.setattr(prod, "checkout_revision", lambda: dict(
        sha="a"*40, tracked_changes=False, untracked_files=False))
    monkeypatch.setattr(cv2, "getNumThreads", lambda: 1)
    monkeypatch.setattr(cv2.ocl, "useOpenCL", lambda: False)
    return prod.Request(corpus, root/"plan", _digest(root/"plan"), root/"schedule", m,
                        "baseline", root/"generated.onnx", root/"left")


def _model(monkeypatch, r, *, fault=None):
    calls = []

    def fake(role, path):
        assert path == r.weights
        calls.append("load")
        meta = _lines(r.plan)[0]["models"][role]["detector"]

        class Adapter:
            def metadata(self):
                result = dict(meta, load_wall_seconds=.3)
                if fault == "adapter":
                    result["model_id"] = "other"
                if fault == "settings":
                    result["settings"]["score_threshold"] = .01
                if fault == "clock":
                    result["load_wall_seconds"] = float("nan")
                return result

            def detect(self, image):
                calls.append(image.shape)
                if fault == "raise":
                    raise OSError("test interruption")
                if fault == "mutate":
                    image[0, 0, 0] += 1
                return ()
        return Adapter()

    monkeypatch.setattr(prod, "_load", fake)
    return calls


def _clean(r):
    assert not r.destination.exists() and not list(r.destination.parent.glob(".bottle-*"))


@pytest.mark.parametrize("partition", ["train", "validation"])
def test_native_pair(request_data, monkeypatch, partition):
    r = request_data
    if partition == "train":
        root = r.plan.parent/"other"
        root.mkdir()
        generate(root, partition)
        m = root/"prepared"
        r = replace(r, plan=root/"plan", plan_sha256=_digest(root/"plan"), media_root=m,
                    schedule=root/"schedule", corpus=hand.Corpus(
                        partition, m/"manifest.jsonl", m/"media-index.jsonl",
                        m/"provenance.jsonl", root/"references"))
    calls = _model(monkeypatch, r)
    deliveries = {}
    for role in ("baseline", "candidate"):
        req = replace(r, role=role, destination=r.plan.parent/("new-"+role))
        p = prod.produce(req, current=lambda arg: arg == req)
        assert p.report["frames_exported"] == len(p.detect_wall_ns) == len(p.detect_cpu_ns) == 3
        assert all(t >= 0 for t in p.detect_cpu_ns + p.detect_wall_ns)
        deliveries[role] = d = p.delivery
        assert set(req.destination.iterdir()) == {d.predictions, d.receipts}
        assert d.receipts.read_bytes() == req.schedule.read_bytes()
        assert not d.receipts.samefile(req.schedule)
        assert [x["objects"] for x in _lines(d.predictions)[1:-1]] == [[], [], []]
        binding = [req.plan_sha256, role, _digest(d.predictions), _digest(d.receipts)]
        assert d.seal == sha256(_bytes(binding)).hexdigest()
        with pytest.raises(ValueError):
            prod.produce(req, current=lambda arg: arg == req)
    assert calls == ["load", (8, 12, 3), (9, 13, 3), (10, 14, 3)]*2
    result = hand.verify(r.corpus, plan=r.plan, plan_sha256=r.plan_sha256, **deliveries)
    assert result["both_present"] == 3 and not result["evaluation_performed"]


@pytest.mark.parametrize("field,value", [
    ("role", "other"), ("role", 1), ("plan_sha256", "z"*64), ("plan_sha256", "a"*63),
    ("corpus", None), ("destination", Path("relative")), ("weights", "weights.onnx"),
])
def test_invalid_request(request_data, field, value):
    with pytest.raises(ValueError):
        replace(request_data, **{field: value})


@pytest.mark.parametrize("grant", [None, 1, False, "true", {}])
def test_no_scope_even_before_plan_read(request_data, monkeypatch, grant):
    r = request_data
    r.plan.unlink()
    calls = _model(monkeypatch, r)
    with pytest.raises(PermissionError):
        prod.produce(r, current=lambda _: grant)
    assert not calls
    _clean(r)


def test_role_authorized_separately(request_data, monkeypatch):
    r = request_data
    calls = _model(monkeypatch, r)
    with pytest.raises(PermissionError):
        prod.produce(replace(r, role="candidate"), current=lambda arg: arg == r)
    assert not calls
    _clean(r)


@pytest.mark.parametrize("after", [1, 2, 3, 4])
def test_withdrawal_after_load_or_any_forward(request_data, monkeypatch, after):
    r = request_data
    calls = _model(monkeypatch, r)
    with pytest.raises(PermissionError):
        prod.produce(r, current=lambda arg: arg == r and len(calls) < after)
    assert len(calls) == after
    _clean(r)


@pytest.mark.parametrize("effect", ["withdraw", "new-output", "checkout", "backend"])
def test_failure_at_publication(request_data, monkeypatch, effect):
    r = request_data
    _model(monkeypatch, r)
    final = False
    original = hand._export

    def interrupt(*args):
        nonlocal final
        pin = original(*args)
        final = True
        if effect == "new-output":
            r.destination.mkdir()
            (r.destination/"previous").write_text("keep")
        if effect == "checkout":
            monkeypatch.setattr(prod, "checkout_revision", lambda: dict(
                sha="a"*40, tracked_changes=True, untracked_files=False))
        if effect == "backend":
            monkeypatch.setattr(cv2.ocl, "useOpenCL", lambda: True)
        return pin
    monkeypatch.setattr(hand, "_export", interrupt)
    with pytest.raises((ValueError, PermissionError, FileExistsError)):
        prod.produce(r, current=lambda arg: not final or effect != "withdraw")
    assert final
    if effect == "new-output":
        assert {p.name for p in r.destination.iterdir()} == {"previous"}
    else:
        _clean(r)


@pytest.mark.parametrize("fault", ["adapter", "settings", "clock", "raise", "mutate"])
def test_untrusted_or_failed_adapter(request_data, monkeypatch, fault):
    r = request_data
    calls = _model(monkeypatch, r, fault=fault)
    with pytest.raises((ValueError, OSError)):
        prod.produce(r, current=lambda arg: arg == r)
    assert len(calls) == (2 if fault in ("raise", "mutate") else 1)
    _clean(r)


@pytest.mark.parametrize("change", ["plan", "schedule", "manifest", "annotations", "provenance",
                                    "media_index", "dirty", "revision", "untracked", "threads",
                                    "opencl", "partition", "budget", "recipe", "metadata"])
def test_preflight_before_model_load(request_data, monkeypatch, change):
    r = request_data
    calls = _model(monkeypatch, r)
    if change in ("plan", "schedule"):
        f = getattr(r, change)
        f.write_bytes(f.read_bytes()+b"\n")
    elif change in ("dirty", "revision", "untracked"):
        monkeypatch.setattr(prod, "checkout_revision", lambda: dict(
            sha="b"*40 if change == "revision" else "a"*40,
            tracked_changes=change == "dirty", untracked_files=change == "untracked"))
    elif change == "threads":
        monkeypatch.setattr(cv2, "getNumThreads", lambda: 8)
    elif change == "opencl":
        monkeypatch.setattr(cv2.ocl, "useOpenCL", lambda: True)
    elif change == "partition":
        r = replace(r, corpus=replace(r.corpus, partition="train"))
    elif change in ("budget", "recipe", "metadata"):
        doc, = _lines(r.plan)
        if change == "budget":
            doc["metadata"]["max_forwards"] = 2
        if change == "recipe":
            doc["models"]["candidate"]["recipe"] = "a"*64
        if change == "metadata":
            doc["metadata"]["warmup_forwards"] = 1
        r.plan.write_bytes(_bytes(doc)+b"\n")
        r = replace(r, plan_sha256=_digest(r.plan))
    else:
        f = getattr(r.corpus, change)
        f.write_bytes(f.read_bytes()+b"\n")
    with pytest.raises(ValueError):
        prod.produce(r, current=lambda arg: arg == r)
    assert not calls
    _clean(r)


@pytest.mark.parametrize("wrong", ["missing", "corrupt", "bgr", "shape"])
def test_never_forward_unexpected_native_pixels(request_data, monkeypatch, wrong):
    r = request_data
    calls = _model(monkeypatch, r)
    second = r.media_root/"images/frame_000000000001.png"
    if wrong == "missing":
        second.unlink()
    elif wrong == "corrupt":
        second.write_bytes(second.read_bytes()+b"\n")
    else:
        decode = cv2.imdecode

        def altered(*a):
            frame = decode(*a)
            if frame.shape[0] == 9:
                if wrong == "shape":
                    return frame[:-1]
                frame[0, 1] = np.zeros(3, dtype=np.uint8)
            return frame
        monkeypatch.setattr(cv2, "imdecode", altered)
    with pytest.raises((ValueError, OSError)):
        prod.produce(r, current=lambda arg: arg == r)
    assert calls == ["load", (8, 12, 3)]
    _clean(r)


@pytest.mark.parametrize("role", ["baseline", "candidate"])
def test_real_adapter_rejects_bad_weights(request_data, role):
    r = replace(request_data, role=role)
    with pytest.raises(ValueError, match="SHA-256"):
        prod.produce(r, current=lambda arg: arg == r)
    _clean(r)


def test_reject_git_or_media_output(request_data):
    r = request_data
    with pytest.raises(ValueError):
        prod.produce(replace(r, destination=r.media_root/"accidental"), current=lambda _: True)
    (r.destination.parent/".git").mkdir()
    with pytest.raises(ValueError):
        prod.produce(r, current=lambda _: True)
    _clean(r)


@pytest.mark.parametrize("name", ["manifest", "media_index", "provenance", "annotations"])
def test_changed_stream_between_inventory_and_prediction(request_data, monkeypatch, name):
    r = request_data
    calls = _model(monkeypatch, r)
    original = prod._schedule

    def substitute(*args):
        result = original(*args)
        path = getattr(r.corpus, name)
        path.write_bytes(b" " + path.read_bytes())
        return result
    monkeypatch.setattr(prod, "_schedule", substitute)
    with pytest.raises(ValueError, match="Unbound predictor input"):
        prod.produce(r, current=lambda arg: arg == r)
    assert not calls
    _clean(r)


@pytest.mark.parametrize("target", ["predictions.jsonl", "receipts.jsonl"])
def test_recheck_private_files_before_publish(request_data, monkeypatch, target):
    r = request_data
    _model(monkeypatch, r)
    changed = False

    def tamper(arg):
        nonlocal changed
        if not changed:
            for path in arg.destination.parent.glob(".bottle-*/predictions.jsonl"):
                with (path.parent/target).open("ab") as writer:
                    writer.write(b"\n")
                changed = True
        return True

    with pytest.raises(ValueError):
        prod.produce(r, current=tamper)
    assert changed
    _clean(r)
