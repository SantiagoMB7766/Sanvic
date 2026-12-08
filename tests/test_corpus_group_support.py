import hashlib
import io
import json
import random

import pytest

from sanvic.corpus_audit import CorpusSession, audit_corpus
from sanvic.corpus_group_support import GroupSupport, audit_group_support


def encode(*rows):
    return io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in rows))


def inputs(rows, frames):
    manifest = encode(
        {"kind": "corpus_manifest", "schema_version": 1},
        *({"kind": "session", "session_id": s, "group_id": g,
           "partition": p, "frame_count": n,
           "video_sha256": hashlib.sha256(s.encode()).hexdigest()}
          for s, g, p, n in rows),
        {"kind": "end", "sessions": len(rows)},
    )
    refs = encode(
        {"kind": "manifest", "role": "reference", "schema_version": 1},
        *({"kind": "frame", "session_id": s, "frame_index": i,
           "objects": [{"class_id": c, "box": [.1, .2, .5, .6]} for c in cs]}
          for s, i, cs in frames),
        {"kind": "end", "records": len(frames)},
    )
    return manifest, refs


def test_groups_are_not_sessions_and_missing_is_not_negative():
    rows = [
        ("a", "g1", "train", 1), ("b", "g1", "train", 1),
        ("c", "g2", "train", 1), ("d", "g3", "train", 2),
        ("e", "g4", "train", 2), ("f", "g4", "train", 1),
        ("g", "g5", "test", 1),
    ]
    frames = [("a", 0, [0]), ("b", 0, [0]), ("c", 0, [5]),
              ("d", 0, [0]), ("f", 0, [5]), ("g", 0, [])]
    manifest, refs = inputs(rows, frames)
    report = audit_group_support(manifest, refs, (5, 0, 79))
    assert report["target_classes"] == (0, 5, 79)
    assert report["group_independence_verified"] is False
    train = report["partitions"]["train"]
    assert train["groups"] == 4
    assert train["per_class"]["0"] == {
        "complete_positive_groups": 1, "complete_negative_groups": 1,
        "incomplete_positive_groups": 1, "unknown_groups": 1,
    }
    assert train["per_class"]["5"] == {
        "complete_positive_groups": 1, "complete_negative_groups": 1,
        "incomplete_positive_groups": 1, "unknown_groups": 1,
    }
    assert train["per_class"]["79"]["unknown_groups"] == 2
    assert report["partitions"]["test"]["per_class"]["0"]["complete_negative_groups"] == 1
    assert report["partitions"]["validation"]["groups"] == 0
    manifest.seek(0)
    refs.seek(0)
    legacy = audit_corpus(manifest, refs)
    assert legacy["manifest_sha256"] == report["manifest_sha256"]
    assert legacy["annotation_sha256"] == report["annotation_sha256"]
    assert legacy["partitions"]["train"]["per_class"]["0"]["sessions"] == 3
    assert set(legacy["partitions"]["train"]["per_class"]["0"]) == {"instances", "frames", "sessions"}


@pytest.mark.parametrize("bad", [(), (True,), (80,), (-1,), (1, 1), [1], (1.0,)])
def test_invalid_targets(bad):
    with pytest.raises(ValueError):
        GroupSupport(bad)


def test_group_leakage_rejected_by_existing_audit():
    rows = [("a", "same", "train", 1), ("b", "same", "test", 1)]
    with pytest.raises(ValueError, match="crosses partitions"):
        audit_group_support(*inputs(rows, []), (0,))


def test_unexpected_annotation_rejected():
    with pytest.raises(ValueError, match="absent"):
        audit_group_support(*inputs([("a", "g", "train", 1)], [("z", 0, [])]), (0,))


def test_truncated_reference_rejected():
    manifest, refs = inputs([("a", "g", "train", 1)], [("a", 0, [])])
    truncated = io.BytesIO(refs.getvalue().rsplit(b"\n", 2)[0] + b"\n")
    with pytest.raises(ValueError, match="incomplete"):
        audit_group_support(manifest, truncated, (0,))


def test_group_aggregation_matches_set_oracle():
    rng = random.Random(222)
    keys = ("complete_positive_groups", "complete_negative_groups",
            "incomplete_positive_groups", "unknown_groups")
    for _ in range(250):
        groups = {}
        support = GroupSupport((0, 5, 79))
        for i in range(rng.randrange(1, 300)):
            g = str(rng.randrange(30))
            part = ("train", "validation", "test")[int(g) % 3]
            complete = rng.choice([True, False])
            classes = set(rng.sample([0, 5, 79], rng.randrange(4)))
            groups.setdefault(g, []).append((part, complete, classes))
            support.observe(CorpusSession(str(i), g, part, "", 1), complete, classes)
        got = support.summary()
        for part in ("train", "validation", "test"):
            expected = {str(c): dict.fromkeys(keys, 0) for c in (0, 5, 79)}
            subset = [rows for rows in groups.values() if rows[0][0] == part]
            for rows in subset:
                for c in (0, 5, 79):
                    complete = all(row[1] for row in rows)
                    positive = any(c in row[2] for row in rows)
                    k = keys[(0 if positive else 1) if complete else (2 if positive else 3)]
                    expected[str(c)][k] += 1
            assert got[part] == {"groups": len(subset), "per_class": expected}


def test_cli_exclusive_publication(monkeypatch, tmp_path, capsys):
    from sanvic.corpus_group_support import main

    manifest, refs = inputs([("a", "g", "train", 1)], [("a", 0, [])])
    inventory, labels, output = (tmp_path / name for name in ("manifest", "labels", "report"))
    inventory.write_bytes(manifest.getvalue())
    labels.write_bytes(refs.getvalue())
    monkeypatch.setattr("sys.argv", [
        "corpus_group_support", "--manifest", str(inventory),
        "--annotations", str(labels), "--class-id", "0", "--report", str(output),
    ])
    main()
    saved = output.read_text()
    assert saved == capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert output.read_text() == saved
