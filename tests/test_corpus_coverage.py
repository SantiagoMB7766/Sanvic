import hashlib
from io import BytesIO
import json
import random

from sanvic.corpus_audit import CorpusSession
from sanvic.corpus_group_support import GroupSupport
from tools.corpus_lineage import Origin, audit_development


def test_only_complete_groups_and_all_observed_classes_matter():
    support = GroupSupport((39,))
    for i, (group, full, classes) in enumerate((
        ("a", True, {39}), ("a", True, {79}), ("b", True, set()),
        ("c", True, {0}), ("d", False, set()), ("d", True, {39}),
    )):
        support.observe(CorpusSession(str(i), group, "train", "a" * 64, 1), full, classes)
    groups, coverage = support.development_summary()
    assert groups == support.summary()
    assert coverage["train"]["incomplete"] == 1
    assert coverage["validation"]["per_class"]["39"]["minimum_after_one_removal"] is None
    target = coverage["train"]["per_class"]["39"]
    assert target["complete_groups"] == {
        "positive": 1, "negative": 2, "target_only": 0, "target_with_others": 1,
        "empty": 1, "other_classes_only": 1,
    }
    assert target["minimum_after_one_removal"]["negative"] == 1
    assert target["minimum_after_one_removal"]["positive"] == 0


def test_minima_match_removing_whole_groups_by_enumeration():
    rng = random.Random(21)
    for _ in range(100):
        targets = (0, 39, 79)
        support = GroupSupport(targets)
        expected = []
        for g in range(rng.randrange(1, 16)):
            labels = set()
            for s in range(rng.randrange(1, 4)):
                classes = set(rng.sample([0, 1, 39, 78, 79], rng.randrange(4)))
                labels.update(classes)
                session = CorpusSession(f"s{g}_{s}", f"g{g}", "validation", "b"*64, 1)
                support.observe(session, True, classes)
            expected.append(labels)
        _, coverage = support.development_summary()
        for c in targets:
            checks = {
                "positive": lambda x: c in x,
                "negative": lambda x: c not in x,
                "target_only": lambda x: x == {c},
                "target_with_others": lambda x: c in x and len(x) > 1,
                "empty": lambda x: not x,
                "other_classes_only": lambda x: bool(x) and c not in x,
            }
            got = coverage["validation"]["per_class"][str(c)]
            for name, check in checks.items():
                assert got["complete_groups"][name] == sum(map(check, expected))
                assert got["minimum_after_one_removal"][name] == min(
                    sum(check(x) for j, x in enumerate(expected) if i != j)
                    for i in range(len(expected))
                )


def test_development_report_does_not_count_an_empty_session_as_an_empty_group():
    def encode(*rows):
        return b"".join(json.dumps(r).encode() + b"\n" for r in rows)

    origins = tuple(Origin(k, "same", k*64, True, True) for k in ("a", "b"))
    manifest = encode(
        dict(kind="corpus_manifest", schema_version=1),
        *(dict(kind="session", session_id=r.key, group_id=r.group, partition="train",
               frame_count=1, video_sha256=r.sha256) for r in origins),
        dict(kind="end", sessions=2),
    )
    refs = encode(
        dict(kind="manifest", schema_version=1, role="reference"),
        dict(kind="frame", session_id="a", frame_index=0, objects=[]),
        dict(kind="frame", session_id="b", frame_index=0,
             objects=[dict(class_id=0, box=[0.1, 0.1, 0.8, 0.9])]),
        dict(kind="end", records=2),
    )
    report = audit_development(manifest, BytesIO(refs), origins, targets=(39,),
                               annotation_sha256=hashlib.sha256(refs).hexdigest(),
                               authorize=lambda *_: True)
    assert report["audit"]["partitions"]["train"]["negative_sessions"] == 1
    counts = report["coverage"]["train"]["per_class"]["39"]["complete_groups"]
    assert counts["empty"] == 0
    assert counts["other_classes_only"] == 1
