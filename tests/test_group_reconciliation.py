from io import BytesIO, StringIO
import hashlib
import json

import pytest

from sanvic.evaluate_objects import evaluate_streams
from sanvic.group_reconciliation import reconcile_group_reports
from sanvic.object_evaluation import Counts


def _jsonl(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def _session(name, group, partition="test", count=1, digest=None):
    return dict(kind="session", session_id=name, group_id=group,
                partition=partition, frame_count=count,
                video_sha256=digest or hashlib.sha256(name.encode()).hexdigest())


def _inventory(*rows):
    return _jsonl([dict(kind="corpus_manifest", schema_version=1), *rows,
                   dict(kind="end", sessions=len(rows))])


def _frame(name, idx=0, classes=(), predicted=False):
    objects = [dict(class_id=c, box=[.1, .2, .5, .6]) for c in classes]
    if predicted:
        for obj in objects:
            obj["score"] = .9
    return dict(kind="frame", session_id=name, frame_index=idx, objects=objects)


def _dataset(*rows, predicted=False):
    header = dict(kind="manifest", role="predictions" if predicted else "reference",
                  schema_version=1)
    if predicted:
        header["score_floor"] = .1
    return _jsonl([header, *rows, dict(kind="end", records=len(rows))])


def _report(refs, predictions=None, partition="test"):
    if predictions is None:
        predictions = _dataset(predicted=True)
    sink = StringIO()
    evaluate_streams(BytesIO(refs), BytesIO(predictions), session_report=sink,
                     partition=partition)
    return sink.getvalue().encode()


def _run(manifest, refs, a=None, b=None, partition="test"):
    a = _report(refs) if a is None else a
    b = a if b is None else b
    return reconcile_group_reports(*(BytesIO(x) for x in (manifest, refs, a, b)),
                                   partition=partition)


def test_real_reports_group_counts_and_missing_are_preserved():
    manifest = _inventory(_session("a", "train", "train"), _session("b", "g"),
                          _session("c", "g"), _session("d", "h"))
    refs = _dataset(_frame("b", classes=(1,)), _frame("c"), _frame("d", classes=(2,)))
    a = _report(refs, _dataset(_frame("b", classes=(1,), predicted=True),
                              _frame("c", classes=(3,), predicted=True), predicted=True))
    b = _report(refs, _dataset(_frame("d", classes=(2,), predicted=True), predicted=True))
    result = _run(manifest, refs, a, b)
    assert set(result.groups) == {"g", "h"}
    g, h = result.groups["g"], result.groups["h"]
    assert g.baseline == Counts(1, 1, 0)
    assert g.candidate == Counts(0, 0, 1)
    assert (g.frames, g.baseline_missing, g.candidate_missing) == (2, 0, 2)
    assert h.baseline == Counts(0, 0, 1)
    assert h.candidate == Counts(1, 0, 0)
    for field, raw in (("manifest_sha256", manifest), ("reference_sha256", refs),
                       ("baseline_report_sha256", a), ("candidate_report_sha256", b)):
        assert getattr(result, field) == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("kind", ["cross_group", "duplicate_digest", "foreign_partition",
                                  "missing_frame", "out_of_range", "absent_session",
                                  "wrong_report_partition", "empty_partition",
                                  "trailing_manifest", "trailing_report"])
def test_reconciliation_rejects_bad_inputs(kind):
    rows = [_session("a", "g"), _session("b", "h", "train")]
    frames = [_frame("a")]
    if kind == "cross_group":
        rows[1]["group_id"] = "g"
    elif kind == "duplicate_digest":
        rows[1]["video_sha256"] = rows[0]["video_sha256"]
    elif kind == "foreign_partition":
        frames.append(_frame("b"))
    elif kind == "missing_frame":
        rows[0]["frame_count"] = 2
    elif kind == "out_of_range":
        frames = [_frame("a", 1)]
    elif kind == "absent_session":
        frames.append(_frame("z"))
    elif kind == "empty_partition":
        rows[0]["partition"] = "train"
        frames = []
    manifest, refs = _inventory(*rows), _dataset(*frames)
    report = _report(refs, partition="train" if kind == "wrong_report_partition" else "test")
    if kind == "trailing_manifest":
        manifest += b"\n"
    if kind == "trailing_report":
        report += b"\n"
    with pytest.raises(ValueError):
        _run(manifest, refs, report)


def test_reference_hash_and_per_session_class_support_checked_independently():
    manifest = _inventory(_session("a", "g"), _session("b", "h"))
    refs = _dataset(_frame("a", classes=(1,)), _frame("b", classes=(2,)))
    swapped = _dataset(_frame("a", classes=(2,)), _frame("b", classes=(1,)))
    wrong = _report(swapped)
    # Even a footer claiming the correct hash cannot hide swapped class support.
    rows = [json.loads(line) for line in wrong.splitlines()]
    rows[-1]["summary"]["reference_sha256"] = hashlib.sha256(refs).hexdigest()
    with pytest.raises(ValueError, match="class support"):
        _run(manifest, refs, _jsonl(rows))
    # Equal counts but differing bytes also fail (metadata/whitespace included).
    rows = [json.loads(line) for line in _report(refs).splitlines()]
    rows[-1]["summary"]["reference_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="fingerprint"):
        _run(manifest, refs, _jsonl(rows))


def test_missing_report_session_is_not_silently_removed():
    manifest = _inventory(_session("a", "g"), _session("b", "h"))
    refs = _dataset(_frame("a"), _frame("b"))
    with pytest.raises(ValueError, match="Report session"):
        _run(manifest, refs, _report(_dataset(_frame("a"))))
