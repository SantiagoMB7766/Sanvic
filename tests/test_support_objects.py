from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO

import pytest

from sanvic import detection, nanodet
from sanvic.corpus_preflight import CorpusRequirements
from test_compare_grouped_objects import _dataset, _frame, _jsonl, _session
from test_support_provenance import plan
from tools.mvp16 import canonical, fingerprint
from tools.support_objects import Receipt, compare_validation, verified_detectors


def test_wrong_export_stops_before_native_parser(tmp_path):
    wrong = tmp_path / "wrong"
    wrong.write_bytes(b"invalid")
    with pytest.raises(ValueError, match="mismatch"):
        verified_detectors(wrong, wrong)


def test_native_receipts_bind_pixels_and_keep_missing_positives():
    manifest = _jsonl(dict(kind="corpus_manifest", schema_version=1),
                      *(_session(x, x, "validation") for x in "abc"), dict(kind="end", sessions=3))
    refs = _dataset(_frame("a", 1), _frame("b"), _frame("c", 1))
    export = _dataset(_frame("a", 1, True), _frame("b", predicted=True), predicted=True)
    receipts = [Receipt((x, 0), x*64, 640, 480, None, "policy" if x == "c" else None,
                        ("blur",)) for x in "abc"]
    ledger = sha256("".join(canonical(vars(r))+"\n" for r in receipts).encode()).hexdigest()
    req = CorpusRequirements((1,), ("validation",))
    base, _ = plan()
    left = replace(base, groups=sha256(manifest).hexdigest(), reference=sha256(refs).hexdigest(),
                   candidate=detection.MODEL_SHA256, partition="validation", admissions=ledger,
                   protocol=fingerprint([asdict(req), 31, 41, .5, .4]))
    right = replace(left, candidate=nanodet.MODEL_SHA256)
    attested = dict(isolated=True, rights=True, adjudicated_exhaustive=True, independent_groups=True,
                    media_aligned=True, protocol_frozen=True, evaluation_authorized=True)

    def compare(other, source=export):
        return compare_validation(
            left, right, BytesIO(manifest), BytesIO(refs), BytesIO(export), BytesIO(source),
            (receipts, other), requirements=req, approved=(left.seal, right.seal), attestations=attested,
            available={m.MODEL_SHA256: (m.MODEL_SIZE_BYTES, m.MODEL_SHA256) for m in (detection, nanodet)},
            export_seals=tuple(fingerprint([r.seal, sha256(export).hexdigest()]) for r in (left, right)),
            seed=31, resamples=41, min_iou=.5, score_threshold=.4)

    report = compare(receipts)
    assert report["conditions"]["blur"]["statistics"]["candidate"]["false_negatives"] == 1
    assert report["conditions"]["blur"]["support"] == dict(frames=3, omitted=1, empty_reference=1)
    assert report["admissions"]["neither_present"] == 1
    with pytest.raises(ValueError, match="Native"):
        compare([replace(receipts[0], pixels="d"*64), *receipts[1:]])
    with pytest.raises(ValueError, match="native admission"):
        compare(receipts, _dataset(_frame("a", predicted=True), _frame("c", predicted=True), predicted=True))
    attested["adjudicated_exhaustive"] = False
    with pytest.raises(ValueError, match="adjudicated_exhaustive"):
        compare([], b"not opened")
