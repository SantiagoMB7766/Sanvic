import hashlib
import io
import json
import sys

import pytest

from sanvic.corpus_audit import audit_corpus, main


def jsonl(*rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def session(name, partition="train", group=None, count=2, digest=None):
    return {
        "kind": "session",
        "session_id": name,
        "group_id": name if group is None else group,
        "partition": partition,
        "frame_count": count,
        "video_sha256": hashlib.sha256(name.encode()).hexdigest() if digest is None else digest,
    }


def manifest(*rows):
    return jsonl(
        {"kind": "corpus_manifest", "schema_version": 1},
        *rows,
        {"kind": "end", "sessions": len(rows)},
    )


def annotation(name, index, *classes):
    return {
        "kind": "frame",
        "session_id": name,
        "frame_index": index,
        "objects": [{"class_id": c, "box": [.1, .2, .5, .6]} for c in classes],
    }


def annotations(*rows):
    return jsonl(
        {"kind": "manifest", "role": "reference", "schema_version": 1},
        *rows,
        {"kind": "end", "records": len(rows)},
    )


def run(inventory, labels):
    return audit_corpus(io.BytesIO(inventory), io.BytesIO(labels))


def test_coverage_counts_unique_frame_session_and_negative_support():
    inventory = manifest(
        session("a", group="one"), session("b", group="one"),
        session("c", "validation"), session("d", "test"),
    )
    labels = annotations(
        annotation("a", 0, 3, 3, 5), annotation("a", 1, 3),
        annotation("b", 0, 3),
        annotation("c", 1),
        annotation("d", 0), annotation("d", 1),
    )
    result = run(inventory, labels)
    train, validation, test = (result["partitions"][part] for part in ("train", "validation", "test"))
    assert train["groups"] == 1
    assert train["per_class"] == {
        "3": {"instances": 4, "frames": 3, "sessions": 2},
        "5": {"instances": 1, "frames": 1, "sessions": 1},
    }
    assert train["fully_annotated_sessions"] == train["partially_annotated_sessions"] == 1
    assert validation["negative_sessions"] == 0
    assert validation["missing_annotation_frames"] == 1
    assert test["negative_sessions"] == 1
    assert result["manifest_sha256"] == hashlib.sha256(inventory).hexdigest()
    assert result["annotation_sha256"] == hashlib.sha256(labels).hexdigest()
    assert result["media_verified"] is False
    assert run(inventory, labels) == result


def test_unknown_labels_are_neither_negative_nor_implicitly_complete():
    result = run(manifest(session("a")), annotations())
    train = result["partitions"]["train"]
    assert train["sessions_without_annotations"] == 1
    assert train["negative_sessions"] == train["fully_annotated_sessions"] == 0
    assert train["missing_annotation_frames"] == 2
    assert result["partitions"]["test"]["sessions"] == 0


@pytest.mark.parametrize(
    "rows,pattern",
    [
        ([session("b"), session("a")], "unique and strictly ordered"),
        ([session("a"), session("a")], "unique and strictly ordered"),
        ([session("a", group="g"), session("b", "test", "g")], "crosses partitions"),
        ([session("a"), session("b", "test", digest=session("a")["video_sha256"])], "Duplicate"),
        ([session("a"), session("b", digest=session("a")["video_sha256"])], "Duplicate"),
        ([session("a", "pilot")], "schema"),
        ([session("a", count=True)], "schema"),
        ([session("a", digest="Z" * 64)], "schema"),
        ([session("a") | {"path": "clip.avi"}], "schema"),
        ([], "footer"),
    ],
)
def test_manifest_rejects_bad_formats_duplicates_and_leakage(rows, pattern):
    with pytest.raises(ValueError, match=pattern):
        run(manifest(*rows), annotations())


@pytest.mark.parametrize(
    "labels,pattern",
    [
        (annotations(annotation("A", 0)), "absent"),
        (annotations(annotation("z", 0)), "absent"),
        (annotations(annotation("a", 2)), "exceeds"),
        (annotations(annotation("a", 0, 80)), "class"),
        (annotations(annotation("a", 1), annotation("a", 1)), "strictly sorted"),
        (annotations(annotation("a", 0)).rsplit(b"\n", 2)[0] + b"\n", "incomplete"),
    ],
)
def test_reference_must_validate_and_match_the_inventory(labels, pattern):
    with pytest.raises(ValueError, match=pattern):
        run(manifest(session("a")), labels)


def test_session_capacity_and_manifest_footer_are_enforced(monkeypatch):
    monkeypatch.setattr("sanvic.corpus_audit.MAX_SESSIONS", 1)
    with pytest.raises(ValueError, match="capacity"):
        run(manifest(session("a"), session("b")), annotations())
    with pytest.raises(ValueError, match="trailing data"):
        run(manifest(session("a")) + b"\n", annotations())


def test_cli_publishes_only_complete_reports_and_never_overwrites(monkeypatch, tmp_path, capsys):
    inventory, labels, output = (tmp_path / name for name in ("manifest", "labels", "report"))
    inventory.write_bytes(manifest(session("a")))
    labels.write_bytes(annotations(annotation("a", 2)))
    monkeypatch.setattr(
        sys, "argv",
        ["corpus_audit", "--manifest", str(inventory), "--annotations", str(labels), "--report", str(output)],
    )
    with pytest.raises(SystemExit) as failed:
        main()
    assert failed.value.code == 1
    assert not output.exists()
    assert capsys.readouterr().out == ""
    labels.write_bytes(annotations(annotation("a", 0)))
    main()
    saved = output.read_text()
    assert saved == capsys.readouterr().out
    with pytest.raises(SystemExit) as exists:
        main()
    assert exists.value.code == 1
    assert output.read_text() == saved


def test_many_repeated_classes_preserve_counts_and_partition_isolation():
    inventory = manifest(
        session("a", "train", count=3),
        session("b", "train", count=1),
        session("c", "test", count=2),
    )
    labels = annotations(
        annotation("a", 0, *([0] * 500)),
        annotation("a", 2, 0, 79, 79),
        annotation("b", 0, 79),
        annotation("c", 0, 0, 0), annotation("c", 1),
    )
    result = run(inventory, labels)["partitions"]
    assert result["train"]["per_class"] == {
        "0": {"instances": 501, "frames": 2, "sessions": 1},
        "79": {"instances": 3, "frames": 2, "sessions": 2},
    }
    assert result["test"]["per_class"] == {
        "0": {"instances": 2, "frames": 1, "sessions": 1},
    }
    assert result["train"]["missing_annotation_frames"] == 1
    assert result["train"]["negative_sessions"] == 0
    assert result["validation"]["per_class"] == {}
