import hashlib
import io
import json
import sys

import pytest

from sanvic.review_agreement import compare_reviews, main


def lines(*rows):
    return ("\n".join(json.dumps(row) for row in rows) + "\n").encode()


def manifest(count=6):
    return lines({"kind": "corpus_manifest", "schema_version": 1},
                 {"kind": "session", "session_id": "s1", "group_id": "g1",
                  "partition": "train", "video_sha256": "a" * 64, "frame_count": count},
                 {"kind": "end", "sessions": 1})


def frame(index, *objects, session="s1"):
    return {"kind": "frame", "session_id": session, "frame_index": index, "objects": list(objects)}


def reference(*rows):
    return lines({"kind": "manifest", "schema_version": 1, "role": "reference"},
                 *rows, {"kind": "end", "records": len(rows)})


BOX = {"class_id": 0, "box": [.1, .1, .9, .9]}
OTHER = {"class_id": 1, "box": [.1, .1, .9, .9]}


def run(a, b, count=6, **kwargs):
    return compare_reviews(io.BytesIO(manifest(count)), io.BytesIO(a), io.BytesIO(b),
                           min_iou=.5, **kwargs)


def test_disagreement_missing_and_explicit_empty_are_distinct():
    a = reference(frame(0, BOX), frame(1), frame(2, BOX), frame(4, BOX))
    b = reference(frame(0, BOX), frame(1), frame(3), frame(4, OTHER))
    report = io.StringIO()
    result = run(a, b, report=report)
    assert [result[k] for k in ("reviewed_both", "reviewed_a_only", "reviewed_b_only",
                                "reviewed_neither", "both_empty", "all_boxes_matched_frames",
                                "box_disagreement_frames")] == [3, 1, 1, 1, 1, 2, 1]
    assert result["boxes"] == {"matched_boxes": 1, "unmatched_a": 1, "unmatched_b": 1}
    assert result["per_class"]["0"] == {"matched_boxes": 1, "unmatched_a": 1, "unmatched_b": 0}
    assert result["per_class"]["1"]["unmatched_b"] == 1
    assert result["review_a_sha256"] == hashlib.sha256(a).hexdigest()
    assert not result["independent_review_verified"] and not result["media_alignment_verified"]
    rows = [json.loads(row) for row in report.getvalue().splitlines()]
    assert [row["status"] for row in rows[1:-1]] == ["review_b_missing", "review_a_missing", "box_disagreement"]
    assert [row["frame_index"] for row in rows[1:-1]] == [2, 3, 4]
    assert rows[-1]["summary"] == result
    swapped = run(b, a)
    assert swapped["boxes"]["matched_boxes"] == result["boxes"]["matched_boxes"]
    assert swapped["per_class"]["0"]["unmatched_b"] == 1


def test_empty_and_sparse_large_inventory_without_enumerating_frames():
    empty = reference()
    result = run(empty, empty, count=2**63 - 1)
    assert result["reviewed_neither"] == 2**63 - 1
    assert result["reviewed_both"] == result["both_empty"] == 0
    assert result["identical_inputs"]
    assert result["boxes"] == {"matched_boxes": 0, "unmatched_a": 0, "unmatched_b": 0}


def test_matching_is_one_to_one_and_uses_iou():
    duplicate = reference(frame(0, BOX, BOX))
    one = reference(frame(0, BOX))
    assert run(duplicate, one)["boxes"] == {"matched_boxes": 1, "unmatched_a": 1, "unmatched_b": 0}
    far = {"class_id": 0, "box": [.91, .91, 1., 1.]}
    assert run(one, reference(frame(0, far)))["boxes"] == {
        "matched_boxes": 0, "unmatched_a": 1, "unmatched_b": 1,
    }


@pytest.mark.parametrize("bad", [reference(frame(6)), reference(frame(0, session="s2")),
                                  reference(frame(1), frame(0)), reference(frame(0)) + b"\n",
                                  reference(frame(0)).splitlines(keepends=True)[0]])
def test_both_inputs_must_be_complete_and_in_manifest(bad):
    for a, b in ((bad, reference()), (reference(), bad)):
        with pytest.raises(ValueError):
            run(a, b)


@pytest.mark.parametrize("iou", [0, -1, 2, True, float("nan"), float("inf")])
def test_invalid_threshold(iou):
    with pytest.raises(ValueError):
        compare_reviews(io.BytesIO(manifest()), io.BytesIO(reference()),
                        io.BytesIO(reference()), min_iou=iou)


def test_cli_exclusive_publication_and_cleanup(tmp_path, monkeypatch):
    m, a, b, out = (tmp_path / name for name in ("m.jsonl", "a.jsonl", "b.jsonl", "out.jsonl"))
    m.write_bytes(manifest())
    a.write_bytes(reference(frame(0, BOX)))
    b.write_bytes(reference(frame(0, OTHER)) + b"\n")
    monkeypatch.setattr(sys, "argv", ["review_agreement", "--manifest", str(m),
        "--review-a", str(a), "--review-b", str(b), "--min-iou", ".5", "--report", str(out)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and not out.exists()
    assert not list(tmp_path.glob(".sanvic-*.tmp"))
    b.write_bytes(reference(frame(0, OTHER)))
    main()
    original = out.read_bytes()
    with pytest.raises(SystemExit):
        main()
    assert out.read_bytes() == original


@pytest.mark.parametrize("report_enabled", [False, True])
def test_explicit_empty_common_frames_need_no_temporary_evaluator(monkeypatch, report_enabled):
    import sanvic.review_agreement as module

    original = module.ObjectEvaluator
    evaluators = []

    def spy(*args, **kwargs):
        evaluator = original(*args, **kwargs)
        evaluators.append(evaluator)
        return evaluator

    monkeypatch.setattr(module, "ObjectEvaluator", spy)
    a = reference(*(frame(i) for i in range(20)), frame(20))
    b = reference(*(frame(i) for i in range(20)), frame(21))
    report = io.StringIO() if report_enabled else None
    result = run(a, b, count=23, report=report)
    assert len(evaluators) == 1
    assert evaluators[0].frames == 20
    assert result["reviewed_both"] == result["both_empty"] == result["all_boxes_matched_frames"] == 20
    assert result["reviewed_a_only"] == result["reviewed_b_only"] == result["reviewed_neither"] == 1
    assert result["box_disagreement_frames"] == 0
    assert result["boxes"] == {"matched_boxes": 0, "unmatched_a": 0, "unmatched_b": 0}
    assert result["per_class"] == {}
    if report is not None:
        rows = [json.loads(row) for row in report.getvalue().splitlines()]
        assert [row["status"] for row in rows[1:-1]] == ["review_b_missing", "review_a_missing"]
        assert rows[-1]["summary"] == result


def test_cotejo_does_not_match_rows_across_sessions():
    inventory = lines({"kind": "corpus_manifest", "schema_version": 1},
                      {"kind": "session", "session_id": "s1", "group_id": "g1",
                       "partition": "train", "video_sha256": "a" * 64, "frame_count": 1},
                      {"kind": "session", "session_id": "s2", "group_id": "g2",
                       "partition": "train", "video_sha256": "b" * 64, "frame_count": 1},
                      {"kind": "end", "sessions": 2})
    a = reference(frame(0, BOX, session="s1"))
    b = reference(frame(0, BOX, session="s2"))
    output = io.StringIO()
    result = compare_reviews(io.BytesIO(inventory), io.BytesIO(a), io.BytesIO(b),
                             min_iou=.5, report=output)
    assert result["reviewed_a_only"] == result["reviewed_b_only"] == 1
    assert result["reviewed_both"] == result["reviewed_neither"] == 0
    assert result["boxes"] == {"matched_boxes": 0, "unmatched_a": 0, "unmatched_b": 0}
    assert [row["session_id"] for row in
            [json.loads(line) for line in output.getvalue().splitlines()][1:-1]] == ["s1", "s2"]
