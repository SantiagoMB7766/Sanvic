import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tracemalloc

import pytest

from sanvic.compare_objects import compare_reports, main
from sanvic.evaluate_objects import evaluate_streams
from sanvic.object_dataset import new_output
from sanvic.object_evaluation import Counts
from sanvic.session_reports import SessionReportReader


def header():
    return {
        "kind": "manifest",
        "schema_version": 1,
        "role": "session_object_evaluation",
        "partition": "test",
        "evaluation_scope": "all_annotated_frames",
        "min_iou": 0.5,
        "score_threshold": 0.4,
        "num_classes": 80,
        "max_boxes_per_frame": 500,
    }


def metrics(counts, frames, aligned, missing):
    total = Counts()
    for c in counts.values():
        total += c
    return {
        "schema_version": 1,
        "matching": "maximum_cardinality_per_frame_and_class",
        "min_iou": 0.5,
        "score_threshold": 0.4,
        "frames_evaluated": frames,
        "aligned_prediction_frames": aligned,
        "missing_prediction_frames": missing,
        "micro": total.as_dict(),
        "per_class": {str(k): v.as_dict() for k, v in counts.items()},
    }


def session(name="a", counts=None, frames=2, aligned=1):
    return {
        "kind": "session",
        "session_id": name,
        **metrics(
            {11: Counts(1, 0, 1)} if counts is None else counts,
            frames,
            aligned,
            frames - aligned,
        ),
    }


def report_rows(sessions=None):
    sessions = [session()] if sessions is None else sessions
    counts = {}
    for row in sessions:
        for key, v in row["per_class"].items():
            counts[key] = counts.get(key, Counts()) + Counts(
                v["true_positives"], v["false_positives"], v["false_negatives"]
            )
    result = metrics(
        counts,
        *(
            sum(row[k] for row in sessions)
            for k in (
                "frames_evaluated",
                "aligned_prediction_frames",
                "missing_prediction_frames",
            )
        ),
    )
    result.update(
        evaluation_scope="all_annotated_frames",
        sessions_evaluated=len(sessions),
        reference_sha256="a" * 64,
        prediction_sha256="b" * 64,
        prediction_score_floor=0.1,
    )
    return [
        header(),
        *sessions,
        {"kind": "end", "sessions": len(sessions), "summary": result},
    ]


def encoded(rows):
    return b"".join(
        json.dumps(row, separators=(",", ":")).encode() + b"\n" for row in rows
    )


def test_public_manifest_cannot_change_validated_reader_contract():
    rows = report_rows()
    rows[1]["score_threshold"] = rows[-1]["summary"]["score_threshold"] = 0.3
    reader = SessionReportReader(BytesIO(encoded(rows)))
    reader.manifest["score_threshold"] = 0.3
    with pytest.raises(ValueError, match="parameters disagree"):
        list(reader)


def test_public_manifest_snapshot_does_not_invalidate_valid_input():
    reader = SessionReportReader(BytesIO(encoded(report_rows())))
    snapshot = reader.manifest
    snapshot["num_classes"] = 1
    snapshot["partition"] = "train"
    assert len(list(reader)) == 1
    assert reader.manifest["num_classes"] == 80
    assert reader.manifest["partition"] == "test"


@pytest.mark.parametrize("output_flag", ["--report", "--sessions-report"])
def test_comparison_rejects_dangling_output_before_work(monkeypatch, capsys, tmp_path, output_flag):
    baseline, candidate, target = (tmp_path / name for name in ("a.jsonl", "b.jsonl", "out.jsonl"))
    baseline.write_bytes(encoded(report_rows()))
    candidate.write_bytes(encoded(report_rows()))
    try:
        target.symlink_to(tmp_path / "absent.jsonl")
    except OSError:
        pytest.skip("Symlink creation unavailable on this platform")
    monkeypatch.setattr(sys, "argv", ["compare", "--baseline", str(baseline),
        "--candidate", str(candidate), output_flag, str(target)])
    monkeypatch.setattr("sanvic.compare_objects.compare_reports", lambda *a, **k: pytest.fail("Comparison started"))
    with pytest.raises(SystemExit):
        main()
    captured = capsys.readouterr()
    assert "Report already exists" in captured.err
    assert captured.out == ""
    assert target.is_symlink()


def compare(a, b, **kwargs):
    return compare_reports(BytesIO(encoded(a)), BytesIO(encoded(b)), **kwargs)


def test_real_evaluator_output_roundtrips_with_verified_hash_and_counts():
    folder = Path(__file__).resolve().parents[1] / "examples" / "objects"
    sink = StringIO()
    with (
        (folder / "reference.jsonl").open("rb") as refs,
        (folder / "predictions.jsonl").open("rb") as preds,
    ):
        original = evaluate_streams(refs, preds, session_report=sink, partition="test")
    data = sink.getvalue().encode()
    reader = SessionReportReader(BytesIO(data))
    with pytest.raises(RuntimeError):
        _ = reader.sha256
    with pytest.raises(RuntimeError):
        _ = reader.summary
    assert len(list(reader)) == 1
    assert reader.summary == original
    assert reader.sha256 == hashlib.sha256(data).hexdigest()
    reader.summary["micro"]["true_positives"] = -1
    assert reader.summary["micro"]["true_positives"] == 1
    assert list(reader) == []


def test_comparison_known_differences_by_session_class_and_global():
    a = report_rows(
        [session("a"), session("b", counts={11: Counts(0, 1, 1)}, frames=1, aligned=1)]
    )
    b = report_rows(
        [
            session("a", counts={11: Counts(2, 0, 0)}, aligned=2),
            session("b", counts={11: Counts(0, 0, 1)}, frames=1, aligned=0),
        ]
    )
    b[-1]["summary"]["prediction_sha256"] = "c" * 64
    sink = StringIO()
    result = compare(a, b, session_report=sink)
    assert result["sessions_compared"] == 2
    assert result["direction"] == "candidate_minus_baseline"
    assert result["delta"]["micro"] == {
        "true_positives": 1,
        "false_positives": -1,
        "false_negatives": -1,
        "precision": 0.5,
        "recall": pytest.approx(1 / 3),
        "f1": 0.4,
    }
    assert result["per_class_delta"]["11"] == result["delta"]["micro"]
    assert result["delta"]["aligned_prediction_frames"] == 0
    rows = [json.loads(row) for row in sink.getvalue().splitlines()]
    assert rows[1]["delta"]["aligned_prediction_frames"] == 1
    assert rows[2]["delta"]["aligned_prediction_frames"] == -1
    assert rows[-1]["summary"] == result
    assert result["baseline_report_sha256"] == hashlib.sha256(encoded(a)).hexdigest()


def test_identical_and_empty_reports_do_not_fabricate_defined_deltas():
    result = compare(report_rows(), report_rows())
    assert result["delta"]["micro"]["f1"] == 0
    result = compare(report_rows([]), report_rows([]))
    assert result["sessions_compared"] == 0
    assert result["delta"]["micro"]["f1"] is None
    a = report_rows([session(counts={11: Counts(0, 0, 2)}, aligned=0)])
    b = report_rows([session(counts={11: Counts(2, 0, 0)}, aligned=2)])
    result = compare(a, b)
    assert result["delta"]["micro"]["precision"] is None
    assert result["delta"]["micro"]["recall"] == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("partition", "validation"),
        ("score_threshold", 0.5),
        ("min_iou", 0.6),
        ("num_classes", 79),
        ("max_boxes_per_frame", 499),
    ],
)
def test_incompatible_manifests_fail_before_any_session_output(field, value):
    b = report_rows()
    b[0][field] = value
    sink = StringIO()
    with pytest.raises(ValueError, match="identical"):
        compare(report_rows(), b, session_report=sink)
    assert sink.getvalue() == ""


@pytest.mark.parametrize(
    "change", ["reference_hash", "session_id", "extra_session", "reference_counts"]
)
def test_different_reference_or_session_support_is_rejected(change):
    a, b = report_rows(), report_rows()
    if change == "reference_hash":
        b[-1]["summary"]["reference_sha256"] = "d" * 64
    elif change == "session_id":
        b = report_rows([session("z")])
    elif change == "extra_session":
        b = report_rows([session(), session("z")])
    else:
        b = report_rows([session(counts={11: Counts(1, 0, 2)})])
    with pytest.raises(ValueError):
        compare(a, b)


@pytest.mark.parametrize(
    "position,field,value",
    [
        (0, "schema_version", True),
        (0, "role", "wrong"),
        (0, "partition", "unknown"),
        (0, "min_iou", True),
        (0, "score_threshold", -1),
        (0, "num_classes", True),
        (1, "schema_version", True),
        (1, "matching", "greedy"),
        (1, "min_iou", 0.6),
        (1, "frames_evaluated", -1),
        (1, "aligned_prediction_frames", True),
        (1, "missing_prediction_frames", 0),
        (1, "session_id", "private space"),
        (1, "micro", []),
        (1, "per_class", []),
        (-1, "sessions", True),
        (-1, "sessions", 2),
    ],
)
def test_invalid_report_fields(position, field, value):
    rows = report_rows()
    rows[position][field] = value
    with pytest.raises(ValueError):
        list(SessionReportReader(BytesIO(encoded(rows))))


@pytest.mark.parametrize(
    "mutation",
    [
        "bad_ratio",
        "bool_count",
        "negative_count",
        "class_total",
        "noncanonical_class",
        "class_capacity",
        "too_many_objects",
        "zero_session",
        "summary_frames",
        "summary_classes",
        "summary_sessions",
        "bad_hash",
        "bad_floor",
        "unknown_field",
        "null_ratio",
        "missing_footer",
        "trailing",
        "duplicate_session",
    ],
)
def test_corrupt_rows_or_footer_never_yield_a_valid_digest(mutation):
    rows = report_rows()
    if mutation == "bad_ratio":
        rows[1]["per_class"]["11"]["recall"] = 0.9
    elif mutation == "bool_count":
        rows[1]["micro"]["true_positives"] = True
    elif mutation == "negative_count":
        rows[1]["micro"]["false_positives"] = -1
    elif mutation == "class_total":
        rows[1]["micro"] = Counts(0, 0, 2).as_dict()
    elif mutation == "noncanonical_class":
        rows[1]["per_class"]["011"] = rows[1]["per_class"].pop("11")
    elif mutation == "class_capacity":
        rows[1]["per_class"]["80"] = rows[1]["per_class"].pop("11")
    elif mutation == "too_many_objects":
        rows = report_rows([session(counts={11: Counts(1001, 0, 0)})])
    elif mutation == "zero_session":
        rows = report_rows([session(counts={}, frames=0, aligned=0)])
    elif mutation == "summary_frames":
        rows[-1]["summary"]["frames_evaluated"] = 3
        rows[-1]["summary"]["missing_prediction_frames"] = 2
    elif mutation == "summary_classes":
        rows[-1]["summary"]["per_class"]["12"] = rows[-1]["summary"]["per_class"].pop(
            "11"
        )
    elif mutation == "summary_sessions":
        rows[-1]["summary"]["sessions_evaluated"] = 2
    elif mutation == "bad_hash":
        rows[-1]["summary"]["reference_sha256"] = "bogus"
    elif mutation == "bad_floor":
        rows[-1]["summary"]["prediction_score_floor"] = 0.6
    elif mutation == "unknown_field":
        rows[1]["identity"] = "unsupported"
    elif mutation == "null_ratio":
        rows = report_rows([session(counts={})])
        rows[1]["micro"]["precision"] = 0
    elif mutation == "missing_footer":
        rows.pop()
    elif mutation == "trailing":
        rows.append({})
    else:
        rows = report_rows([session(), session()])
    reader = SessionReportReader(BytesIO(encoded(rows)))
    with pytest.raises(ValueError):
        list(reader)
    with pytest.raises(ValueError, match="cannot resume"):
        next(reader)
    with pytest.raises(RuntimeError):
        _ = reader.sha256


@pytest.mark.parametrize(
    "data",
    [b"{}\n", b'{"kind":NaN}\n', b'{"kind":1,"kind":2}\n', b"\xff\n", b"x" * 262145],
)
def test_shared_parser_rejects_bad_json_and_oversized_rows(data):
    with pytest.raises(ValueError):
        SessionReportReader(BytesIO(data))


def test_cli_publishes_only_complete_results_and_protects_existing_files(
    monkeypatch, capsys, tmp_path
):
    base, candidate, report, sessions = (
        tmp_path / p for p in ("base", "candidate", "report", "sessions")
    )
    base.write_bytes(encoded(report_rows()))
    bad = report_rows()
    bad[-1]["summary"]["reference_sha256"] = (
        "c" * 64
    )  # Fails after session rows were written.
    candidate.write_bytes(encoded(bad))
    args = [
        "compare",
        "--baseline",
        str(base),
        "--candidate",
        str(candidate),
        "--report",
        str(report),
        "--sessions-report",
        str(sessions),
    ]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert capsys.readouterr().out == ""
    assert set(tmp_path.iterdir()) == {base, candidate}
    candidate.write_bytes(base.read_bytes())
    main()
    result = json.loads(capsys.readouterr().out)
    assert result == json.loads(report.read_text())
    assert json.loads(sessions.read_text().splitlines()[-1])["summary"] == result
    original = report.read_bytes(), sessions.read_bytes()
    with pytest.raises(SystemExit):
        main()
    assert capsys.readouterr().out == ""
    assert (report.read_bytes(), sessions.read_bytes()) == original


def test_large_stream_of_reports_keeps_no_session_history():
    class GeneratedReport:
        def __init__(self, count):
            self.count, self.position = count, -1
            self.row = session(counts={}, frames=1, aligned=0)
            self.footer = report_rows([])[-1]
            self.footer["sessions"] = count
            self.footer["summary"].update(
                sessions_evaluated=count,
                frames_evaluated=count,
                missing_prediction_frames=count,
            )

        def readline(self, limit):
            assert 0 < limit <= 262145
            if self.position == -1:
                row = header()
            elif self.position < self.count:
                row = {**self.row, "session_id": f"s{self.position:08d}"}
            else:
                row = self.footer
            self.position += 1
            return encoded([row])

        def read(self, size):
            assert size == 1
            return b""

    class Sink:
        rows = 0

        def write(self, text):
            self.rows += 1

    sink = Sink()
    tracemalloc.start()
    try:
        result = compare_reports(
            GeneratedReport(10000), GeneratedReport(10000), session_report=sink
        )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result["sessions_compared"] == 10000
    assert sink.rows == 10002
    assert peak < 2_000_000  # Python allocations only, not RSS/native memory/energy.


def test_api_output_sink_is_transactional_when_wrapped_in_new_output(tmp_path):
    path = tmp_path / "sessions"
    a, b = report_rows(), report_rows()
    b[-1]["sessions"] = 2
    with pytest.raises(ValueError):
        with new_output(path) as sink:
            compare(a, b, session_report=sink)
    assert not list(tmp_path.iterdir())


def test_comparison_rejects_different_annotated_frame_count():
    with pytest.raises(ValueError, match="frame counts"):
        compare(report_rows(), report_rows([session(frames=3)]))


def test_maximum_class_vocabulary_fits_bounded_output_lines():
    rows = report_rows(
        [session(counts={k: Counts(1, 0, 0) for k in range(1000)}, aligned=2)]
    )
    rows[0]["num_classes"] = 1000
    sink = StringIO()
    result = compare(rows, rows, session_report=sink)
    assert len(result["per_class_delta"]) == 1000
    assert all(
        len(line.encode()) + 1 <= 262144 for line in sink.getvalue().splitlines()
    )


def test_comparison_cli_rejects_duplicate_output_paths(monkeypatch, capsys, tmp_path):
    path = tmp_path / "unused"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compare",
            "--baseline",
            str(path),
            "--candidate",
            str(path),
            "--report",
            str(path),
            "--sessions-report",
            str(path),
        ],
    )
    with pytest.raises(SystemExit):
        main()
    assert capsys.readouterr().out == ""
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("value", [-1e-16, 1 + 1e-15])
def test_ratio_tolerance_does_not_accept_values_outside_unit_interval(value):
    rows = report_rows(
        [session(counts={11: Counts(0, 1, 0) if value < 0 else Counts(1, 0, 0)})]
    )
    rows[1]["micro"]["precision"] = value
    with pytest.raises(ValueError):
        list(SessionReportReader(BytesIO(encoded(rows))))


def test_summary_only_skips_unused_deltas_and_keeps_same_global_result(monkeypatch):
    from sanvic import compare_objects

    a = report_rows([session("a"), session("b", counts={11: Counts(0, 0, 2)}, aligned=0)])
    b = report_rows([
        session("a", counts={11: Counts(2, 0, 0), 12: Counts(0, 1, 0)}, aligned=2),
        session("b", counts={11: Counts(0, 0, 2)}, aligned=0),
    ])
    calls = []
    original = compare_objects._compare_rows

    def track(left, right):
        calls.append(left.get("session_id"))
        return original(left, right)

    monkeypatch.setattr(compare_objects, "_compare_rows", track)
    result = compare(a, b)
    assert calls == [None]  # Only the final summary needs deltas.
    assert result["per_class_delta"]["12"]["precision"] is None
    calls.clear()
    sink = StringIO()
    assert compare(a, b, session_report=sink) == result
    assert calls == ["a", "b", None]
    assert json.loads(sink.getvalue().splitlines()[-1])["summary"] == result


@pytest.mark.parametrize("stream_deltas", [False, True])
def test_comparison_rejects_swapped_support_even_with_identical_global_totals(stream_deltas):
    a = report_rows([
        session("a", counts={11: Counts(1, 0, 1)}),
        session("b", counts={12: Counts(1, 0, 1)}),
    ])
    b = report_rows([
        session("a", counts={12: Counts(1, 0, 1)}),
        session("b", counts={11: Counts(1, 0, 1)}),
    ])
    assert a[-1] == b[-1]
    with pytest.raises(ValueError, match="reference class counts"):
        compare(a, b, session_report=StringIO() if stream_deltas else None)


@pytest.mark.parametrize("stream_deltas", [False, True])
def test_comparison_still_validates_ratios_before_using_counts(stream_deltas):
    a, b = report_rows(), report_rows()
    b[1]["per_class"]["11"]["recall"] = .9
    with pytest.raises(ValueError, match="Metrics do not agree"):
        compare(a, b, session_report=StringIO() if stream_deltas else None)
