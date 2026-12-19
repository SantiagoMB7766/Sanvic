from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO

import cv2
import numpy as np
import pytest

from sanvic.detection import DetectionSettings
from sanvic.evaluate_objects import evaluate_streams
from sanvic.prepare_image_corpus import prepare_images
from test_predict_image_corpus import Detector, jsonl, references
from tools.accel_inputs import Input, Validation, capture_validation
from tools.mvp16 import canonical, fingerprint


@pytest.fixture
def generated(tmp_path):
    dest = tmp_path/"prepared"
    manifest = [{"kind": "corpus_manifest", "schema_version": 1}]
    index = [{"kind": "media_index", "schema_version": 1}]
    schedule = []
    receipts = []
    for key, value in (("b", 20), ("c", 30)):
        frame = np.full((8, 12, 3), [value, 90, 120], dtype=np.uint8)
        ok, png = cv2.imencode(".png", frame)
        assert ok
        (tmp_path/f"{key}.png").write_bytes(png.tobytes())
        manifest.append(dict(kind="session", session_id=key, group_id=key, partition="validation",
                             frame_count=1, video_sha256=sha256(png.tobytes()).hexdigest()))
        index.append(dict(kind="media", session_id=key, relative_path=f"{key}.png"))
        digest = sha256(frame.tobytes()).hexdigest()
        schedule.append(Input(key, 12, 8, digest, ("generated",)))
        receipts.append(dict(key=(key, 0), width=12, height=8, pixels=digest,
                             pts_ns=None, rejected=None, conditions=("generated",)))
    footer = dict(kind="end", sessions=2)
    prepare_images(BytesIO(jsonl(*manifest, footer)), BytesIO(jsonl(*index, footer)), tmp_path, dest)
    m, i, p = [(dest/k).read_bytes() for k in ("manifest.jsonl", "media-index.jsonl", "provenance.jsonl")]
    refs = references("b", "c")
    ledger = sha256("".join(canonical(r)+"\n" for r in receipts).encode()).hexdigest()
    plan = Validation("f"*64, "a"*64, sha256(m).hexdigest(),
                      fingerprint([sha256(i).hexdigest(), sha256(p).hexdigest()]),
                      sha256(refs).hexdigest(), DetectionSettings(), tuple(schedule), ledger)
    detector = Detector()
    detector.metadata = lambda: dict(model_sha256="a"*64, settings=asdict(plan.settings))
    return plan, detector, dict(manifest=m, index=i, provenance=p, annotations=refs,
                                media_root=dest, factory=lambda: detector)


def test_native_receipts_reach_official_box_evaluator(generated):
    plan, detector, args = generated
    result = capture_validation(plan, permitted=lambda token: token == plan.seal, **args)
    assert detector.seen == [20, 30]
    assert [r["pixels"] for r in result["receipts"]] == [s.pixels for s in plan.schedule]
    assert result["report"]["frames_exported"] == 2
    micro = evaluate_streams(BytesIO(args["annotations"]), BytesIO(result["predictions"]))["micro"]
    assert (micro["true_positives"], micro["false_positives"], micro["false_negatives"]) == (1, 0, 0)
    assert result["detect_wall_ns"]["p50"] <= result["detect_wall_ns"]["p99"]


def test_drift_or_withdrawal_prevents_publication(generated):
    plan, detector, args = generated
    drift = replace(plan.schedule[0], pixels="d"*64)
    with pytest.raises(ValueError, match="BGR"):
        capture_validation(replace(plan, schedule=(drift, plan.schedule[1])), permitted=lambda _: True, **args)
    with pytest.raises(ValueError, match="detector"):
        capture_validation(replace(plan, candidate="b"*64), permitted=lambda _: True, **args)
    assert not detector.seen
    with pytest.raises(PermissionError):
        capture_validation(plan, permitted=lambda _: not detector.seen, **args)
    assert detector.seen == [20]
