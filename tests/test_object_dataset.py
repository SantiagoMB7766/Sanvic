import hashlib
from io import BytesIO, StringIO
import json
import sys
import tracemalloc

import pytest

from sanvic.object_dataset import FrameReader, PredictionWriter, new_output
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction
from sanvic.evaluate_objects import evaluate_streams, main


def encoded(records):
    return b"".join(
        json.dumps(row, separators=(",", ":")).encode() + b"\n" for row in records
    )


def manifest(role):
    result = {"kind": "manifest", "schema_version": 1, "role": role}
    if role == "predictions":
        result["score_floor"] = 0
    return result


@pytest.mark.parametrize("metadata", [None, [], "invalid", {1: "a", "1": "b"}, {"nested": [{1: 0, "1": 1}]}])
def test_export_manifest_rejects_unreadable_metadata_before_writing(metadata):
    output = StringIO()
    with pytest.raises(ValueError):
        PredictionWriter(output, "s01", metadata)
    assert output.getvalue() == ""


def frame(index=0, session="s01", *, prediction=False, empty=False):
    item = {"class_id": 11, "box": [0.2, 0.1, 0.8, 0.7]}
    if prediction:
        item["score"] = 0.9
    return {
        "kind": "frame",
        "session_id": session,
        "frame_index": index,
        "objects": [] if empty else [item],
    }


def dataset(role, rows=()):
    return encoded([manifest(role), *rows, {"kind": "end", "records": len(rows)}])


def evaluate(refs=(), preds=(), **kwargs):
    return evaluate_streams(
        BytesIO(dataset("reference", refs)),
        BytesIO(dataset("predictions", preds)),
        **kwargs,
    )


def test_stream_alignment_counts_missing_frames_and_preserves_input_fingerprints():
    refs = dataset("reference", [frame(0), frame(1), frame(2, empty=True)])
    preds = dataset(
        "predictions", [frame(0, prediction=True), frame(2, prediction=True)]
    )
    result = evaluate_streams(BytesIO(refs), BytesIO(preds))
    assert result["micro"]["true_positives"] == 1
    assert result["micro"]["false_positives"] == result["micro"]["false_negatives"] == 1
    assert result["micro"]["precision"] == result["micro"]["recall"] == 0.5
    assert result["missing_prediction_frames"] == 1
    assert result["aligned_prediction_frames"] == 2
    assert result["reference_sha256"] == hashlib.sha256(refs).hexdigest()
    assert result["prediction_sha256"] == hashlib.sha256(preds).hexdigest()


def test_multiple_sessions_never_cross_match():
    result = evaluate([frame(0, "a"), frame(0, "b")], [frame(0, "b", prediction=True)])
    assert result["sessions_evaluated"] == 2
    assert result["micro"]["true_positives"] == result["micro"]["false_negatives"] == 1


def test_empty_datasets_and_empty_prediction_frame_have_explicit_coverage():
    result = evaluate()
    assert result["micro"]["precision"] is None
    assert result["frames_evaluated"] == 0
    result = evaluate([frame()], [frame(prediction=True, empty=True)])
    assert result["aligned_prediction_frames"] == 1
    assert result["missing_prediction_frames"] == 0
    assert result["micro"]["false_negatives"] == 1


@pytest.mark.parametrize(
    "refs,preds",
    [
        ([], [frame(prediction=True)]),
        ([frame(1)], [frame(0, prediction=True)]),
        ([frame(0)], [frame(1, prediction=True)]),
        ([frame(0, "b")], [frame(0, "a", prediction=True)]),
    ],
)
def test_unannotated_predictions_fail_instead_of_being_treated_as_background(
    refs, preds
):
    with pytest.raises(ValueError, match="no corresponding annotation"):
        evaluate(refs, preds)


@pytest.mark.parametrize("role", ["reference", "predictions"])
@pytest.mark.parametrize(
    "rows", [[frame(), frame()], [frame(2), frame(1)], [frame(0, "b"), frame(1, "a")]]
)
def test_duplicate_or_unordered_keys(role, rows):
    for row in rows:
        if role == "predictions":
            row["objects"][0]["score"] = 0.9
    with pytest.raises(ValueError):
        list(FrameReader(BytesIO(dataset(role, rows)), role))


@pytest.mark.parametrize(
    "data",
    [
        b"",
        encoded([manifest("reference")]),
        encoded([manifest("reference"), {"kind": "end", "records": 1}]),
        dataset("reference") + b"\n",
        dataset("reference") + b"{}",
        b'{"kind":"manifest","kind":"manifest","schema_version":1,"role":"reference"}\n',
        b"\xff\n",
        b'{"kind":NaN}\n',
        b'{"metadata":1e400}\n',
        b"[" * 3000 + b"0" + b"]" * 3000,
        encoded([{"kind": "manifest", "schema_version": True, "role": "reference"}]),
    ],
)
def test_malformed_or_incomplete_streams_are_rejected(data):
    with pytest.raises(ValueError):
        list(FrameReader(BytesIO(data), "reference"))


@pytest.mark.parametrize(
    "field,value",
    [
        ("session_id", "contains private spaces"),
        ("session_id", "a" * 65),
        ("frame_index", True),
        ("frame_index", -1),
        ("frame_index", 2**63),
        ("objects", "invalid"),
    ],
)
def test_bad_frame_fields(field, value):
    row = frame()
    row[field] = value
    with pytest.raises(ValueError):
        list(FrameReader(BytesIO(dataset("reference", [row])), "reference"))


@pytest.mark.parametrize(
    "change",
    [
        {"class_id": True},
        {"class_id": 80},
        {"class_id": -1},
        {"box": [0, 0, 0, 1]},
        {"box": [0, 0, 1]},
        {"box": [False, 0, 1, 1]},
        {"score": True},
        {"score": 2**2000},
        {"score": -1},
        {"identity": "not supported"},
    ],
)
def test_bad_prediction_objects(change):
    row = frame(prediction=True)
    row["objects"][0].update(change)
    with pytest.raises(ValueError):
        list(FrameReader(BytesIO(dataset("predictions", [row])), "predictions"))


def test_role_score_floor_and_reader_capacities():
    with pytest.raises(ValueError):
        FrameReader(BytesIO(dataset("reference")), "predictions")
    rows = [
        manifest("predictions"),
        frame(prediction=True),
        {"kind": "end", "records": 1},
    ]
    rows[0]["score_floor"] = 0.95
    with pytest.raises(ValueError, match="below declared"):
        list(FrameReader(BytesIO(encoded(rows)), "predictions"))
    rows[0]["score_floor"] = 0.6
    with pytest.raises(ValueError, match="below the export"):
        evaluate_streams(
            BytesIO(dataset("reference", [frame()])),
            BytesIO(encoded(rows)),
            score_threshold=0.5,
        )
    row = frame()
    row["objects"] *= 2
    with pytest.raises(ValueError, match="capacity"):
        list(
            FrameReader(BytesIO(dataset("reference", [row])), "reference", max_boxes=1)
        )
    with pytest.raises(ValueError, match="byte limit"):
        list(
            FrameReader(
                BytesIO(dataset("reference", [row])),
                "reference",
                max_line_bytes=128,
            )
        )


def test_hash_is_only_available_after_footer_validation():
    reader = FrameReader(BytesIO(dataset("reference", [frame()])), "reference")
    next(reader)
    with pytest.raises(RuntimeError):
        _ = reader.sha256
    assert list(reader) == []
    assert len(reader.sha256) == 64


def test_writer_roundtrip_and_state_validation():
    output = StringIO()
    writer = PredictionWriter(output, "demo", {}, score_floor=0.4)
    prediction = ObjectPrediction(ObjectBox(11, Box(0.2, 0.1, 0.8, 0.7)), 0.9)
    writer.write(2, (prediction,))
    with pytest.raises(ValueError):
        writer.write(2, ())
    writer.write(4, ())
    writer.finish()
    with pytest.raises(RuntimeError):
        writer.finish()
    with pytest.raises(ValueError):
        writer.write(5, ())
    parsed = list(FrameReader(BytesIO(output.getvalue().encode()), "predictions"))
    assert [row.frame_index for row in parsed] == [2, 4]
    assert parsed[0].predicted == (prediction,)
    assert parsed[1].predicted == ()


def test_new_output_does_not_replace_existing_files_or_publish_failed_writes(tmp_path):
    target = tmp_path / "output.jsonl"
    with pytest.raises(RuntimeError):
        with new_output(target) as handle:
            handle.write("partial")
            raise RuntimeError("simulated failure")
    assert not target.exists()
    assert not list(tmp_path.iterdir())
    with pytest.raises(FileExistsError):
        with new_output(target) as handle:
            handle.write("candidate")
            target.write_text("other concurrent writer")
    assert target.read_text() == "other concurrent writer"
    with pytest.raises(FileExistsError):
        with new_output(target):
            pass
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("output_flag", ["--report", "--sessions-report"])
def test_evaluation_rejects_dangling_output_before_evaluating(monkeypatch, capsys, tmp_path, output_flag):
    refs, preds, target = (tmp_path / name for name in ("refs.jsonl", "preds.jsonl", "out.jsonl"))
    refs.write_bytes(dataset("reference"))
    preds.write_bytes(dataset("predictions"))
    try:
        target.symlink_to(tmp_path / "absent.jsonl")
    except OSError:
        pytest.skip("Symlink creation unavailable on this platform")
    monkeypatch.setattr(sys, "argv", ["evaluate", "--annotations", str(refs),
        "--predictions", str(preds), output_flag, str(target), "--partition", "test"])
    monkeypatch.setattr("sanvic.evaluate_objects.evaluate_streams", lambda *a, **k: pytest.fail("Evaluation started"))
    with pytest.raises(SystemExit):
        main()
    captured = capsys.readouterr()
    assert "Report already exists" in captured.err
    assert captured.out == ""
    assert target.is_symlink()


def test_evaluation_cli_only_reports_complete_valid_data(monkeypatch, capsys, tmp_path):
    refs, preds, report = (
        tmp_path / name for name in ["refs.jsonl", "preds.jsonl", "result.json"]
    )
    refs.write_bytes(dataset("reference", [frame()]))
    preds.write_bytes(dataset("predictions"))
    args = [
        "evaluate",
        "--annotations",
        str(refs),
        "--predictions",
        str(preds),
        "--report",
        str(report),
    ]
    monkeypatch.setattr(sys, "argv", args)
    main()
    result = json.loads(capsys.readouterr().out)
    assert result == json.loads(report.read_text())
    assert result["micro"]["false_negatives"] == 1
    preds.write_bytes(encoded([manifest("predictions")]))
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert capsys.readouterr().out == ""
    assert json.loads(report.read_text()) == result


class GeneratedFrames:
    """No backing dataset buffer and no unbounded read operation."""

    def __init__(self, role, count):
        self.role, self.count, self.position = role, count, -1

    def readline(self, limit):
        assert 0 < limit <= 262145
        if self.position == -1:
            row = manifest(self.role)
        elif self.position < self.count:
            row = frame(self.position, empty=True)
        else:
            row = {"kind": "end", "records": self.count}
        self.position += 1
        return encoded([row])

    def read(self, size):
        assert size == 1
        return b""


def test_large_stream_retains_no_frame_history():
    tracemalloc.start()
    try:
        result = evaluate_streams(
            GeneratedFrames("reference", 10000), GeneratedFrames("predictions", 10000)
        )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result["frames_evaluated"] == result["aligned_prediction_frames"] == 10000
    assert peak < 2_000_000  # Python allocations only; not a claim about RSS.


def test_failed_reader_cannot_be_resumed_into_a_valid_digest():
    data = encoded(
        [manifest("reference"), {"kind": "invalid"}, {"kind": "end", "records": 0}]
    )
    reader = FrameReader(BytesIO(data), "reference")
    with pytest.raises(ValueError):
        next(reader)
    with pytest.raises(ValueError, match="cannot resume"):
        next(reader)
    with pytest.raises(RuntimeError):
        _ = reader.sha256


def test_checked_in_example_matches_documented_metrics():
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "examples" / "objects"
    with (
        (folder / "reference.jsonl").open("rb") as refs,
        (folder / "predictions.jsonl").open("rb") as preds,
    ):
        result = evaluate_streams(refs, preds)
    assert (
        result["micro"]["true_positives"]
        == result["micro"]["false_positives"]
        == result["micro"]["false_negatives"]
        == 1
    )
    assert (
        result["micro"]["precision"]
        == result["micro"]["recall"]
        == result["micro"]["f1"]
        == 0.5
    )


def test_session_reports_preserve_global_counts_coverage_and_null_metrics(monkeypatch):
    from sanvic.object_evaluation import ObjectEvaluator

    calls = []
    update = ObjectEvaluator.update

    def counted_update(self, reference, predicted):
        calls.append(1)
        update(self, reference, predicted)

    monkeypatch.setattr(ObjectEvaluator, "update", counted_update)
    refs = [frame(0, "a"), frame(1, "a"), frame(0, "b"), frame(0, "c", empty=True)]
    preds = [frame(0, "a", prediction=True), frame(0, "b", prediction=True, empty=True)]
    report = StringIO()
    result = evaluate(refs, preds, session_report=report, partition="test")
    assert len(calls) == 4  # Matching occurs once per annotated frame.
    rows = [json.loads(row) for row in report.getvalue().splitlines()]
    assert rows[0]["role"] == "session_object_evaluation"
    assert rows[0]["partition"] == "test"
    assert rows[0]["num_classes"] == 80
    sessions = rows[1:-1]
    assert [row["session_id"] for row in sessions] == ["a", "b", "c"]
    assert sessions[0]["micro"]["recall"] == 0.5
    assert sessions[1]["aligned_prediction_frames"] == 1
    assert sessions[1]["missing_prediction_frames"] == 0
    assert sessions[1]["micro"]["false_negatives"] == 1
    assert sessions[2]["missing_prediction_frames"] == 1
    assert sessions[2]["micro"]["f1"] is None
    for field in ("true_positives", "false_positives", "false_negatives"):
        assert sum(row["micro"][field] for row in sessions) == result["micro"][field]
        assert (
            sum(row["per_class"].get("11", {}).get(field, 0) for row in sessions)
            == result["per_class"]["11"][field]
        )
    for field in (
        "frames_evaluated",
        "aligned_prediction_frames",
        "missing_prediction_frames",
    ):
        assert sum(row[field] for row in sessions) == result[field]
    assert rows[-1] == {"kind": "end", "sessions": 3, "summary": result}
    assert result == evaluate(refs, preds)  # Existing global schema is unchanged.


def test_empty_session_report_has_no_fabricated_session():
    report = StringIO()
    result = evaluate(session_report=report, partition="validation")
    rows = [json.loads(row) for row in report.getvalue().splitlines()]
    assert [row["kind"] for row in rows] == ["manifest", "end"]
    assert rows[-1]["sessions"] == result["sessions_evaluated"] == 0
    assert rows[-1]["summary"]["micro"]["recall"] is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"partition": "test"},
        {"session_report": StringIO()},
        {"session_report": StringIO(), "partition": "unknown"},
    ],
)
def test_session_partition_must_be_explicit_and_have_a_report(kwargs):
    with pytest.raises(ValueError, match="explicit"):
        evaluate(**kwargs)


@pytest.mark.parametrize("bad_role", ["reference", "predictions"])
def test_late_validation_failure_never_publishes_session_report(tmp_path, bad_role):
    rows = [frame(0, "a"), frame(0, "b")]
    predictions = [frame(0, "a", prediction=True), frame(0, "b", prediction=True)]
    refs = dataset("reference", rows)
    preds = dataset("predictions", predictions)
    if bad_role == "reference":
        refs = refs.replace(b'"records":2', b'"records":3')
    else:
        preds = preds.replace(b'"records":2', b'"records":3')
    target = tmp_path / "sessions.jsonl"
    with pytest.raises(ValueError):
        with new_output(target) as sink:
            evaluate_streams(
                BytesIO(refs), BytesIO(preds), session_report=sink, partition="test"
            )
    assert not list(tmp_path.iterdir())


def test_session_report_cli_and_existing_output_protection(
    monkeypatch, capsys, tmp_path
):
    refs, preds, report, sessions = (
        tmp_path / name
        for name in ("refs.jsonl", "preds.jsonl", "summary.json", "sessions.jsonl")
    )
    refs.write_bytes(dataset("reference", [frame()]))
    preds.write_bytes(dataset("predictions"))
    args = [
        "evaluate",
        "--annotations",
        str(refs),
        "--predictions",
        str(preds),
        "--report",
        str(report),
        "--sessions-report",
        str(sessions),
        "--partition",
        "test",
    ]
    monkeypatch.setattr(sys, "argv", args)
    main()
    result = json.loads(capsys.readouterr().out)
    rows = [json.loads(row) for row in sessions.read_text().splitlines()]
    assert rows[-1]["summary"] == result == json.loads(report.read_text())
    original = sessions.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert capsys.readouterr().out == ""
    assert sessions.read_bytes() == original


def test_session_cli_missing_partition_leaves_no_files(monkeypatch, capsys, tmp_path):
    refs, preds, sessions = (tmp_path / name for name in ("refs", "preds", "sessions"))
    refs.write_bytes(dataset("reference"))
    preds.write_bytes(dataset("predictions"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate",
            "--annotations",
            str(refs),
            "--predictions",
            str(preds),
            "--sessions-report",
            str(sessions),
        ],
    )
    with pytest.raises(SystemExit):
        main()
    assert capsys.readouterr().out == ""
    assert set(tmp_path.iterdir()) == {refs, preds}


def test_session_cli_rejects_same_output_path(monkeypatch, capsys, tmp_path):
    refs, preds, output = (tmp_path / name for name in ("refs", "preds", "output"))
    refs.write_bytes(dataset("reference"))
    preds.write_bytes(dataset("predictions"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate",
            "--annotations",
            str(refs),
            "--predictions",
            str(preds),
            "--sessions-report",
            str(output),
            "--report",
            str(output),
            "--partition",
            "test",
        ],
    )
    with pytest.raises(SystemExit):
        main()
    assert capsys.readouterr().out == ""
    assert not output.exists()


def test_many_sessions_do_not_accumulate_in_memory():
    class SessionFrames(GeneratedFrames):
        def readline(self, limit):
            row = json.loads(super().readline(limit))
            if row.get("kind") == "frame":
                row["session_id"] = f"s{row['frame_index']:08d}"
            return encoded([row])

    class DiscardReport:
        def __init__(self):
            self.rows = 0

        def write(self, text):
            self.rows += 1

    sink = DiscardReport()
    tracemalloc.start()
    try:
        result = evaluate_streams(
            SessionFrames("reference", 10000),
            SessionFrames("predictions", 10000),
            session_report=sink,
            partition="test",
        )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result["sessions_evaluated"] == result["aligned_prediction_frames"] == 10000
    assert sink.rows == 10002
    assert peak < 2_000_000  # Python allocations only, not RSS or native buffers.


@pytest.mark.parametrize("score,floor,accepted", [(0., 0., True), (.4, .4, True),
                                                  (.399, .4, False), (1., 1., True)])
def test_reader_score_floor_boundary(score, floor, accepted):
    header = manifest("predictions")
    header["score_floor"] = floor
    row = frame(prediction=True)
    row["objects"][0]["score"] = score
    reader = FrameReader(BytesIO(encoded([header, row, {"kind": "end", "records": 1}])),
                         "predictions")
    if accepted:
        assert len(list(reader)) == 1
        assert reader.sha256
    else:
        with pytest.raises(ValueError, match="below declared"):
            list(reader)


@pytest.mark.parametrize("value", [True, False, None, "1", 10**400, float("inf"), float("nan")])
def test_native_number_rejects_malformed_input(value):
    from sanvic.object_dataset import _number

    with pytest.raises(ValueError):
        _number(value)


def test_native_number_does_not_invoke_spoofed_conversion():
    from sanvic.object_dataset import _number

    calls = []

    class Spoof(type):
        def __eq__(self, other):
            return other is int

    class Fake(metaclass=Spoof):
        def __float__(self):
            calls.append("converted")
            return 0.5

    assert type(Fake()) in (int, float)
    with pytest.raises(ValueError):
        _number(Fake())
    output = StringIO()
    with pytest.raises(ValueError):
        PredictionWriter(output, "s01", {}, score_floor=Fake())
    assert calls == []
    assert output.getvalue() == ""


@pytest.mark.parametrize("value", [0, -0.0, 1, -1, 5e-324, 1e300, 2**53 + 1])
def test_native_number_retains_float_conversion(value):
    from sanvic.object_dataset import _number

    assert _number(value).hex() == float(value).hex()
