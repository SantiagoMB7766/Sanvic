import hashlib
import io
import json
import sys

import pytest

from sanvic.corpus_preflight import CorpusRequirements, check_corpus, main


def encoded(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def corpus(*, partial=False, class_id=0, groups_distinct=True):
    inventory, labels = [], []
    for part in ("validation", "test"):
        for number in range(3):
            name = f"{part}-{number}"
            inventory.append({
                "kind": "session", "session_id": name,
                "group_id": name if groups_distinct else part,
                "partition": part, "frame_count": 2,
                "video_sha256": hashlib.sha256(name.encode()).hexdigest(),
            })
            for index in range(1 if partial else 2):
                labels.append({
                    "kind": "frame", "session_id": name, "frame_index": index,
                    "objects": [] if number == 0 else [
                        {"class_id": class_id, "box": [.1, .2, .5, .6]}
                    ],
                })
    inventory.sort(key=lambda row: row["session_id"])
    labels.sort(key=lambda row: (row["session_id"], row["frame_index"]))
    return (
        encoded([
            {"kind": "corpus_manifest", "schema_version": 1}, *inventory,
            {"kind": "end", "sessions": len(inventory)},
        ]),
        encoded([
            {"kind": "manifest", "role": "reference", "schema_version": 1}, *labels,
            {"kind": "end", "records": len(labels)},
        ]),
    )


def run(data=None, requirements=None):
    return check_corpus(
        *(io.BytesIO(b) for b in (data or corpus())),
        requirements or CorpusRequirements((0,)),
    )


def test_structural_success_keeps_manual_review_and_input_fingerprints():
    inventory, labels = corpus()
    result = run((inventory, labels))
    assert result["structural_requirements_met"] is True
    assert result["failures"] == []
    assert "provenance_and_rights" in result["manual_review_required"]
    assert result["audit"]["media_verified"] is False
    assert result["audit"]["manifest_sha256"] == hashlib.sha256(inventory).hexdigest()
    assert result["audit"]["annotation_sha256"] == hashlib.sha256(labels).hexdigest()
    assert result == run((inventory, labels))


def test_partial_annotations_cannot_pass_or_supply_negative_sessions():
    result = run(corpus(partial=True))
    assert result["structural_requirements_met"] is False
    failures = result["failures"]
    assert sum(f["code"] == "annotations_incomplete" for f in failures) == 2
    assert sum(f["code"] == "negative_sessions_below_minimum" for f in failures) == 2
    assert all(f["missing_frames"] == 3 for f in failures if f["code"] == "annotations_incomplete")


def test_support_for_another_class_never_satisfies_requested_class():
    result = run(corpus(class_id=1))
    assert [f["code"] for f in result["failures"]] == ["positive_sessions_below_minimum"] * 2
    assert all(f["class_id"] == f["actual"] == 0 for f in result["failures"])


def test_total_groups_do_not_claim_positive_group_independence():
    result = run(corpus(groups_distinct=False))
    assert [f["code"] for f in result["failures"]] == ["groups_below_minimum"] * 2
    assert "group_independence_and_class_support_by_group" in result["manual_review_required"]


def test_missing_partition_fails_even_with_valid_nonempty_inventory():
    result = run(requirements=CorpusRequirements((0,), partitions=("train",)))
    assert result["structural_requirements_met"] is False
    assert {f["code"] for f in result["failures"]} == {
        "groups_below_minimum", "negative_sessions_below_minimum",
        "sessions_missing", "positive_sessions_below_minimum",
    }


def test_minima_are_explicit_and_never_automatically_relaxed():
    result = run(requirements=CorpusRequirements((0,), min_positive_sessions=3))
    assert all(f["actual"] == 2 and f["minimum"] == 3 for f in result["failures"])
    assert result["requirements"]["min_positive_sessions"] == 3


@pytest.mark.parametrize("kwargs", [
    {"target_classes": ()}, {"target_classes": (True,)}, {"target_classes": (80,)},
    {"target_classes": (0, 0)}, {"target_classes": [0]},
    {"partitions": ()}, {"partitions": ("test", "test")},
    {"partitions": ("pilot",)}, {"partitions": ([],)},
    {"min_groups": True}, {"min_positive_sessions": 0},
    {"min_negative_sessions": 10001},
])
def test_invalid_requirements_are_rejected(kwargs):
    with pytest.raises(ValueError):
        CorpusRequirements(**({"target_classes": (0,)} | kwargs))


def test_late_invalid_footer_aborts_instead_of_returning_partial_assessment():
    inventory, labels = corpus()
    with pytest.raises(ValueError, match="trailing"):
        run((inventory, labels + b"private-trailing-data\n"))


def invoke(monkeypatch, tmp_path, data):
    inventory, labels, output = (tmp_path / name for name in ("inventory", "labels", "report"))
    inventory.write_bytes(data[0])
    labels.write_bytes(data[1])
    monkeypatch.setattr(sys, "argv", [
        "preflight", "--manifest", str(inventory), "--annotations", str(labels),
        "--class-id", "0", "--report", str(output),
    ])
    return output


def test_cli_success_and_exclusive_publication(monkeypatch, tmp_path, capsys):
    output = invoke(monkeypatch, tmp_path, corpus())
    main()
    saved = output.read_text()
    assert capsys.readouterr().out == saved
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 1
    assert output.read_text() == saved
    assert capsys.readouterr().out == ""


def test_cli_unmet_minima_publish_complete_diagnostic_with_exit_two(monkeypatch, tmp_path, capsys):
    output = invoke(monkeypatch, tmp_path, corpus(partial=True))
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 2
    assert json.loads(output.read_text())["structural_requirements_met"] is False
    assert capsys.readouterr().out == output.read_text()


def test_cli_malformed_input_publishes_nothing_and_hides_paths(monkeypatch, tmp_path, capsys):
    inventory, labels = corpus()
    output = invoke(monkeypatch, tmp_path, (inventory, labels + b"private-secret"))
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 1
    assert not output.exists()
    assert not list(tmp_path.glob(".sanvic-*.tmp"))
    streams = capsys.readouterr()
    assert streams.out == ""
    assert str(tmp_path) not in streams.err and "private-secret" not in streams.err
