import hashlib
import io
import json

import cv2
import numpy as np
import pytest

from sanvic.compare_admissions import compare_admissions
from sanvic.detection import Detection
from sanvic.evaluate_objects import evaluate_streams
from sanvic.object_dataset import FrameReader
from sanvic.predict_image_corpus import predict_image_partition
from sanvic.prepare_image_corpus import prepare_images


def jsonl(*rows):
    return ("\n".join(map(json.dumps, rows)) + "\n").encode()


def references(*ids):
    return jsonl(
        {"kind": "manifest", "schema_version": 1, "role": "reference"},
        *[
            {"kind": "frame", "session_id": s, "frame_index": 0,
             "objects": [{"class_id": 0, "box": [0.25, 0.25, 0.75, 0.75]}] if s == "b" else []}
            for s in ids
        ],
        {"kind": "end", "records": len(ids)},
    )


@pytest.fixture
def prepared(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manifest = [{"kind": "corpus_manifest", "schema_version": 1}]
    index = [{"kind": "media_index", "schema_version": 1}]
    for s, part, value in (("a", "train", 10), ("b", "validation", 20),
                           ("c", "validation", 30), ("d", "test", 40)):
        frame = np.full((8, 12, 3), value, dtype=np.uint8)
        ok, encoded = cv2.imencode(".png", frame)
        assert ok
        payload = encoded.tobytes()
        (source / f"{s}.png").write_bytes(payload)
        manifest.append({"kind": "session", "session_id": s, "group_id": s,
                         "partition": part, "frame_count": 1,
                         "video_sha256": hashlib.sha256(payload).hexdigest()})
        index.append({"kind": "media", "session_id": s, "relative_path": f"{s}.png"})
    footer = {"kind": "end", "sessions": 4}
    dest = tmp_path / "prepared"
    prepare_images(io.BytesIO(jsonl(*manifest, footer)), io.BytesIO(jsonl(*index, footer)),
                   source, dest)
    return dest


class Detector:
    def __init__(self):
        self.seen = []

    def detect(self, frame):
        self.seen.append(int(frame[0, 0, 0]))
        if self.seen[-1] == 20:
            return (Detection(0, "person", 0.9, (3, 2, 9, 6)),)
        return ()

    def metadata(self):
        return {"test_double": True}


def run(prepared, output, factory, *, refs=None, partition="validation", **kwargs):
    if refs is None:
        refs = references("b", "c")
    inputs = [io.BytesIO((prepared / name).read_bytes()) for name in (
        "manifest.jsonl", "media-index.jsonl", "provenance.jsonl",
    )]
    return predict_image_partition(
        *inputs, io.BytesIO(refs), prepared, output, factory,
        partition=partition, **kwargs,
    )


def test_prepared_images_to_prediction_and_evaluation(prepared, tmp_path):
    detector = Detector()
    output = tmp_path / "predictions.jsonl"
    result = run(prepared, output, lambda: detector)
    assert detector.seen == [20, 30]
    assert result["frames_exported"] == 2
    assert result["selected_media_sha256_checked"] is True
    assert result["selected_media_dimensions_checked"] is True
    assert result["human_review_verified"] is result["representativeness_verified"] is False
    raw = output.read_bytes()
    frames = list(FrameReader(io.BytesIO(raw), "predictions"))
    assert [f.key for f in frames] == [("b", 0), ("c", 0)]
    assert not frames[1].predicted
    metrics = evaluate_streams(io.BytesIO(references("b", "c")), io.BytesIO(raw))
    assert metrics["micro"]["true_positives"] == 1
    assert metrics["micro"]["false_positives"] == metrics["micro"]["false_negatives"] == 0
    same = compare_admissions(io.BytesIO(references("b", "c")), io.BytesIO(raw), io.BytesIO(raw))
    assert same["all_reference_frames_present_in_both"] is True
    assert same["baseline_explicit_empty"] == 1
    assert result["reference_sha256"] == metrics["reference_sha256"]


@pytest.mark.parametrize("refs", [
    references("b"), references("c"), references("a", "b", "c"),
    references("b", "c", "d"), references("b", "c") + b"bad\n",
])
def test_bad_references_before_factory(prepared, tmp_path, refs):
    output = tmp_path / "out"
    with pytest.raises(ValueError):
        run(prepared, output, lambda: pytest.fail("model must not load"), refs=refs)
    assert not output.exists()


def test_forward_budget_and_test_authorization(prepared, tmp_path):
    output = tmp_path / "out"
    with pytest.raises(ValueError):
        run(prepared, output, lambda: pytest.fail("model must not load"), max_forwards=1)
    with pytest.raises(ValueError):
        run(prepared, output, lambda: pytest.fail("model must not load"),
            refs=references("d"), partition="test")
    detector = Detector()
    run(prepared, output, lambda: detector, refs=references("d"),
        partition="test", authorize_test=True)
    assert detector.seen == [40]


def test_hash_mismatch_removes_partial_output(prepared, tmp_path):
    output = tmp_path / "out"
    detector = Detector()
    (prepared / "images/frame_000000000002.png").write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        run(prepared, output, lambda: detector)
    assert detector.seen == [20]
    assert not output.exists()
    assert not list(tmp_path.glob(".sanvic-*.tmp"))


def test_provenance_dimensions_rejected_before_decode(prepared, tmp_path, monkeypatch):
    output = tmp_path / "out"
    path = prepared / "provenance.jsonl"
    rows = [json.loads(row) for row in path.read_text().splitlines()]
    rows[2]["png_size"] = [11, 8]
    path.write_bytes(jsonl(*rows))
    monkeypatch.setattr("sanvic.predict_image_corpus.cv2.imdecode",
                        lambda *args: pytest.fail("invalid dimensions must not reach decoder"))
    with pytest.raises(ValueError, match="PNG dimensions"):
        run(prepared, output, Detector)
    assert not output.exists()


def test_index_must_be_canonical_and_complete(prepared, tmp_path):
    output = tmp_path / "out"
    path = prepared / "media-index.jsonl"
    rows = [json.loads(row) for row in path.read_text().splitlines()]
    rows[2]["relative_path"] = "images/wrong.png"
    path.write_bytes(jsonl(*rows))
    with pytest.raises(ValueError, match="canonical"):
        run(prepared, output, lambda: pytest.fail("model must not load"))
    assert not output.exists()


def test_existing_output_prevents_model_load(prepared, tmp_path):
    output = tmp_path / "out"
    output.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        run(prepared, output, lambda: pytest.fail("model must not load"))
    assert output.read_bytes() == b"original"


def test_invalid_predictions_rejected(prepared, tmp_path):
    class Bad(Detector):
        def detect(self, frame):
            return (Detection(80, "invalid", 0.9, (3, 2, 9, 6)),)

    output = tmp_path / "out"
    with pytest.raises(ValueError, match="class range"):
        run(prepared, output, Bad)
    assert not output.exists()
