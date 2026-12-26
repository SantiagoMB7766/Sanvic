"""Synthetic producer and independent byte-level checks for the DEV handoff."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from sanvic import detection, nanodet
from sanvic.detector_lifecycle import Candidate
from sanvic.predict_image_corpus import predict_image_partition
from sanvic.prepare_image_corpus import prepare_images
from tools.bottle_handoff import Corpus, main


def _encode(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()


def _lines(rows):
    return b"".join(_encode(row) + b"\n" for row in rows)


def _rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def _hash(path):
    return sha256(path.read_bytes()).hexdigest()


def _seal(root, role):
    # Independent simulation of the producer's close, before delivery.
    fields = [_hash(root / "plan"), role, _hash(root / role), _hash(root / f"{role}.receipts")]
    (root / "pins" / role).write_bytes(sha256(_encode(fields)).hexdigest().encode() + b"\n")


def _args(root: Path, action: str, partition="validation"):
    args = [action, "--partition", partition]
    for name in ("manifest", "media-index", "provenance"):
        args += ["--" + name, str(root / "prepared" / (name + ".jsonl"))]
    args += ["--annotations", str(root / "references")]
    if action == "prepare":
        return args + ["--revision", "a" * 40, "--environment", str(root / "environment"),
                       "--schedule", str(root / "schedule"), "--report", str(root / "plan")]
    for name in ("plan", "baseline", "candidate"):
        args += [f"--{name}", str(root / name), f"--{name}-pin", str(root / "pins" / name)]
        if name != "plan":
            args += [f"--{name}-receipts", str(root / f"{name}.receipts")]
    return args + ["--report", str(root / "verified")]


def generate(root: Path, partition: str = "validation") -> None:
    """Make a complete artificial case in a fresh directory, without weights."""
    (root / "pins").mkdir()
    manifest = [dict(kind="corpus_manifest", schema_version=1)]
    index = [dict(kind="media_index", schema_version=1)]
    refs = [dict(kind="manifest", schema_version=1, role="reference")]
    schedule = []
    for i, key in enumerate("abc"):
        frame = np.full((8 + i, 12 + i, 3), [10 + i, 40, 90], np.uint8)
        ok, png = cv2.imencode(".png", frame)
        assert ok
        path = root / f"{key}.png"
        path.write_bytes(png.tobytes())
        manifest.append(dict(kind="session", session_id=key, frame_count=1,
                             group_id="one" if i < 2 else "two", partition=partition,
                             video_sha256=_hash(path)))
        index.append(dict(kind="media", session_id=key, relative_path=path.name))
        refs.append(dict(kind="frame", session_id=key, frame_index=0,
                         objects=[] if i == 1 else [dict(class_id=39, box=[0, .1, .5, 1])]))
        schedule.append(dict(key=[key, 0], pixels=sha256(frame.tobytes()).hexdigest(),
                             width=12 + i, height=8 + i, pts_ns=None, rejected=None,
                             conditions=["generated", "small"] if i else []))
    end = dict(kind="end", sessions=3)
    prepared = root / "prepared"
    prepare_images(BytesIO(_lines(manifest + [end])), BytesIO(_lines(index + [end])), root, prepared)
    (root / "references").write_bytes(_lines(refs + [dict(kind="end", records=3)]))
    (root / "schedule").write_bytes(_lines(schedule))
    env = dict(python=platform.python_version(), numpy=np.__version__, opencv=cv2.__version__,
               os=platform.system(), architecture=platform.machine(),
               opencv_threads_reported=1, opencl=False)
    (root / "environment").write_bytes(_lines([env]))
    main(_args(root, "prepare", partition))
    (root / "pins" / "plan").write_bytes(_hash(root / "plan").encode())

    for role, adapter in (("baseline", detection.YoloXDetector),
                          ("candidate", nanodet.NanoDetDetector)):
        receipts = []

        class FakeDetector(adapter):
            # Use the actual adapters' metadata methods, never their ONNX loaders.
            def __init__(self):
                self.settings = detection.DetectionSettings()
                self.load_wall_seconds = .012

            def detect(self, frame):
                position = int(frame[0, 0, 0]) - 10
                receipts.append(dict(key=["abc"[position], 0], height=frame.shape[0],
                                     width=frame.shape[1], pixels=sha256(memoryview(frame)).hexdigest(),
                                     pts_ns=None, rejected=None,
                                     conditions=["generated", "small"] if position else []))
                if position == 2 or (position == 0 and role == "candidate"):
                    return ()
                label = 39 if not position else 40  # Preserve other classes in native exports.
                return (detection.Detection(label, detection.COCO_LABELS[label], .75, (2, 1, 8, 7)),)

        sources = [BytesIO((prepared / f"{name}.jsonl").read_bytes())
                   for name in ("manifest", "media-index", "provenance")]
        with patch.object(cv2, "getNumThreads", return_value=1), \
                patch.object(cv2.ocl, "useOpenCL", return_value=False):
            predict_image_partition(*sources, BytesIO((root / "references").read_bytes()),
                                    prepared, root / role, FakeDetector, partition=partition)
        (root / f"{role}.receipts").write_bytes(_lines(receipts))
        _seal(root, role)


@pytest.fixture
def case(tmp_path):
    generate(tmp_path)
    return tmp_path


def _reject(root, action="verify", extra=()):
    with pytest.raises(SystemExit) as failure:
        main(_args(root, action) + list(extra))
    assert failure.value.code == 1
    assert not (root / ("verified" if action == "verify" else "plan")).exists()
    assert not list(root.glob(".sanvic-*.tmp"))


@pytest.mark.parametrize("partition", ["train", "validation"])
def test_full_producer_and_cli_with_independent_geometry_and_recipes(tmp_path, partition, capsys,
                                                                   monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No real model loading or scoring")

    monkeypatch.setattr(cv2.dnn, "readNetFromONNX", forbidden)
    monkeypatch.setattr("sanvic.object_evaluation.ObjectEvaluator.__init__", forbidden)
    generate(tmp_path, partition)
    plan, = _rows(tmp_path / "plan")
    manifest = _rows(tmp_path / "prepared" / "manifest.jsonl")[1:-1]
    links = [[s["group_id"], s["video_sha256"], row] for s, row in
             zip(manifest, _rows(tmp_path / "schedule"), strict=True)]
    assert plan["geometry_sha256"] == sha256(_lines(links)).hexdigest()
    assert plan["admissions_sha256"] == _hash(tmp_path / "schedule")
    assert plan["revision"] == "a" * 40
    for role, module in (("baseline", detection), ("candidate", nanodet)):
        profile = plan["models"][role]
        assert profile["recipe"] == Candidate(module.MODEL_ID).recipe
        assert profile["detector"]["model_sha256"] == module.MODEL_SHA256
        assert _rows(tmp_path / role)[-2]["objects"] == []
        assert _rows(tmp_path / role)[2]["objects"][0]["class_id"] == 40
    # Verification has neither original media nor the predeclared ledger available.
    (tmp_path / "schedule").unlink()
    for path in (tmp_path / "prepared" / "images").iterdir():
        path.unlink()
    main(_args(tmp_path, "verify", partition))
    result, = _rows(tmp_path / "verified")
    assert result["partition"] == partition and result["class_id"] == 39
    assert result["both_present"] == 3 and result["groups"] == 2
    assert result["manifest_sha256"] == _hash(tmp_path / "prepared" / "manifest.jsonl")
    assert result["reference_sha256"] == _hash(tmp_path / "references")
    assert result["baseline_prediction_sha256"] == _hash(tmp_path / "baseline")
    assert result["candidate_prediction_sha256"] == _hash(tmp_path / "candidate")
    assert result["evaluation_performed"] is result["pixel_identity_verified"] is False
    assert result["native_inference_verified"] is result["rights_verified"] is False
    assert capsys.readouterr() == ("", "")


def test_no_test_partition_even_before_opening_inputs(tmp_path):
    with pytest.raises(ValueError, match="DEV"):
        Corpus("test", *(tmp_path / name for name in "abcd"))
    with pytest.raises(SystemExit) as failure:
        main(_args(tmp_path, "verify", "test"))
    assert failure.value.code == 2


@pytest.mark.parametrize("source,field,value", [
    ("manifest", "partition", "test"), ("manifest", "partition", "train"),
    ("manifest", "frame_count", 2), ("media-index", "relative_path", "other.png"),
    ("provenance", "png_size", [11, 8]), ("provenance", "png_sha256", "d" * 64),
    ("references", "objects", [{"class_id": 40, "box": [0, 0, 1, 1]}]),
    ("references", "frame_index", 1), ("references", "session_id", "aa"),
    ("references", "metadata", {"partition": "test"}),
    ("references", "metadata", {"image_manifest_sha256": "f" * 64}),
    ("references", "metadata", {"prepared_dimensions_checked": 1}),
    ("schedule", "rejected", "policy"), ("schedule", "key", ["a", False]),
    ("schedule", "width", 12.0), ("schedule", "pixels", "invalid"),
    ("schedule", "conditions", ["x", "x"]), ("schedule", "conditions", [1]),
    ("environment", "opencl", 0), ("environment", "opencv_threads_reported", True),
    ("environment", "opencv", "4.9.0"), ("environment", "numpy", "unknown"),
])
def test_prepare_refuses_non_focal_or_inconsistent_agenda(case, source, field, value):
    (case / "plan").unlink()
    path = case / source if source in ("references", "schedule", "environment") else (
        case / "prepared" / f"{source}.jsonl")
    rows = _rows(path)
    rows[0 if source in ("schedule", "environment") or field == "metadata" else 1][field] = value
    path.write_bytes(_lines(rows))
    _reject(case, "prepare")


@pytest.mark.parametrize("error", ["mixed_pixels", "missing_reference", "bad_end", "oversize",
                                   "too_few_forwards", "short_revision", "noncanonical_ledger"])
def test_invalid_predeclaration_cannot_produce_a_plan(case, error):
    (case / "plan").unlink()
    extra = []
    if error == "mixed_pixels":
        # Two different prepared file hashes but the same BGR and geometry across groups.
        path = case / "prepared" / "provenance.jsonl"
        rows = _rows(path)
        rows[3]["png_size"] = rows[1]["png_size"]
        path.write_bytes(_lines(rows))
        ledger = _rows(case / "schedule")
        ledger[2] = dict(ledger[0], key=["c", 0])
        (case / "schedule").write_bytes(_lines(ledger))
    elif error == "missing_reference":
        refs = _rows(case / "references")
        refs.pop(2)  # Absence of the empty reference cannot certify a negative.
        refs[-1]["records"] -= 1
        (case / "references").write_bytes(_lines(refs))
    elif error == "bad_end":
        (case / "references").write_bytes(_lines(_rows(case / "references")[:-1]))
    elif error == "oversize":
        (case / "environment").write_bytes(b" " * 262144 + b"{}")
    elif error == "too_few_forwards":
        extra = ["--max-forwards", "2"]
    elif error == "short_revision":
        extra = ["--revision", "abcdef0"]
    else:
        (case / "schedule").write_bytes((case / "schedule").read_bytes().rstrip())
    _reject(case, "prepare", extra)


@pytest.mark.parametrize("name", ["plan", "baseline", "candidate"])
def test_cannot_self_authorize_or_substitute_external_pin(case, name):
    (case / "pins" / name).write_bytes(b"f" * 64)
    _reject(case)


@pytest.mark.parametrize("change", ["swap", "wrong_role", "recipe", "changed_candidate_pixels"])
def test_two_consistent_exports_alone_are_insufficient(case, change):
    if change == "swap":
        # Re-sealing both files cannot change the producer assigned to each role.
        a, b = case / "baseline", case / "candidate"
        left, right = a.read_bytes(), b.read_bytes()
        a.write_bytes(right)
        b.write_bytes(left)
        _seal(case, "baseline")
        _seal(case, "candidate")
    elif change == "wrong_role":
        fields = [_hash(case / "plan"), "baseline", _hash(case / "candidate"),
                  _hash(case / "candidate.receipts")]
        (case / "pins" / "candidate").write_text(sha256(_encode(fields)).hexdigest())
    elif change == "recipe":
        plan, = _rows(case / "plan")
        plan["models"]["candidate"]["recipe"] = plan["models"]["baseline"]["recipe"]
        (case / "plan").write_bytes(_lines([plan]))
        (case / "pins" / "plan").write_text(_hash(case / "plan"))
        _seal(case, "baseline")
        _seal(case, "candidate")
    else:
        path = case / "candidate.receipts"
        rows = _rows(path)
        rows[0]["pixels"] = rows[2]["pixels"]
        path.write_bytes(_lines(rows))
        _seal(case, "candidate")
    _reject(case)


@pytest.mark.parametrize("name", ["manifest", "media-index", "provenance", "references",
                                  "baseline", "candidate", "plan"])
def test_even_a_byte_change_preserving_valid_json_needs_a_new_commitment(case, name):
    path = case / name if (case / name).exists() else case / "prepared" / f"{name}.jsonl"
    path.write_bytes(b" " + path.read_bytes())
    _reject(case)


def test_group_reassignment_even_with_new_local_plan_requires_external_commitment(case):
    path = case / "prepared" / "manifest.jsonl"
    rows = _rows(path)
    rows[2]["group_id"] = "two"
    path.write_bytes(_lines(rows))
    (case / "plan").unlink()
    main(_args(case, "prepare"))
    assert _hash(case / "plan") != (case / "pins" / "plan").read_text()
    _reject(case)


@pytest.mark.parametrize("field,value", [
    ("pixels", "a" * 64), ("width", 8), ("height", 12), ("pts_ns", 0),
    ("key", ["a", 1]), ("conditions", ["unexpected"]), ("rejected", "unavailable"),
    ("extra", "ignored"),
])
def test_identical_resealed_ledger_changes_in_both_runs_still_conflict_with_plan(case, field, value):
    for role in ("baseline", "candidate"):
        path = case / f"{role}.receipts"
        rows = _rows(path)
        rows[0][field] = value
        path.write_bytes(_lines(rows))
        _seal(case, role)
    _reject(case)


@pytest.mark.parametrize("field,value", [
    ("partition", "train"), ("manifest_sha256", "1" * 64), ("reference_sha256", "2" * 64),
    ("image_provenance_sha256", "3" * 64), ("media_index_sha256", "4" * 64),
    ("study", "archive"), ("max_forwards", 999), ("warmup_forwards", False),
    ("temporal_sequence", 0), ("environment.numpy", "0.1.1"),
    ("detector.model_id", detection.MODEL_ID), ("detector.model_sha256", detection.MODEL_SHA256),
    ("detector.settings.nms_iou", .6), ("detector.settings.pre_nms_top_k", 299),
    ("detector.input_size", [640, 640]), ("detector.preprocessing.color", "BGR"),
    ("detector.backend", "another"), ("detector.score_calibrated", 0),
    ("detector.load_wall_seconds", -1.0), ("detector.output_names", []),
])
def test_resealed_candidate_must_match_exact_frozen_producer(case, field, value):
    path = case / "candidate"
    rows = _rows(path)
    current = rows[0]["metadata"]
    *keys, final = field.split(".")
    for key in keys:
        current = current[key]
    current[final] = value
    path.write_bytes(_lines(rows))
    _seal(case, "candidate")
    _reject(case)


@pytest.mark.parametrize("error", ["missing", "extra", "wrong_key", "duplicate", "bad_footer",
                                   "trailing", "floor", "capacity", "other_class_box", "score",
                                   "no_metadata", "duplicate_key", "truncated_ledger", "extra_ledger"])
def test_structurally_invalid_even_if_production_seal_matches(case, error):
    path = case / "baseline"
    rows = _rows(path)
    if error == "missing":
        rows.pop(-2)  # The omitted row had no detections.
        rows[-1]["records"] -= 1
    elif error == "extra":
        rows.insert(-1, dict(rows[-2], session_id="d"))
        rows[-1]["records"] += 1
    elif error == "wrong_key":
        rows[1]["session_id"] = "aa"
    elif error == "duplicate":
        rows[2]["session_id"] = "a"
    elif error == "bad_footer":
        rows[-1]["records"] = 2
    elif error == "trailing":
        rows.append({})
    elif error == "floor":
        rows[0]["score_floor"] = .3
    elif error == "capacity":
        rows[1]["objects"] *= 51
    elif error == "other_class_box":
        rows[2]["objects"][0]["box"] = [0, 0, 2, 1]
    elif error == "score":
        rows[2]["objects"][0]["score"] = .01
    elif error == "no_metadata":
        del rows[0]["metadata"]
    path.write_bytes(_lines(rows))
    if error == "duplicate_key":
        path.write_bytes(path.read_bytes().replace(b'"kind":', b'"kind":"x","kind":', 1))
    if error.endswith("_ledger"):
        receipts = case / "baseline.receipts"
        native = _rows(receipts)
        receipts.write_bytes(_lines(native[:-1] if error == "truncated_ledger" else native * 2))
    _seal(case, "baseline")
    _reject(case)


def test_distinct_native_files_required_even_for_identical_payloads(case, capsys):
    path = case / "candidate.receipts"
    path.unlink()
    path.hardlink_to(case / "baseline.receipts")
    _reject(case)
    output = capsys.readouterr()
    assert output.out == "" and str(case) not in output.err


def test_existing_report_is_untouched(case):
    path = case / "verified"
    path.write_bytes(b"original")
    with pytest.raises(SystemExit) as failure:
        main(_args(case, "verify"))
    assert failure.value.code == 1
    assert path.read_bytes() == b"original"
