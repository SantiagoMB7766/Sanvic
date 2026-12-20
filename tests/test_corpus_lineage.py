from dataclasses import replace
import hashlib
import io
import json

import pytest

from tools.corpus_lineage import Origin, audit_lineage


A = Origin("a", "train1", "1" * 64, True, True)
B = Origin("b", "eval1", "2" * 64, False, True)


def inventory(a=A, b=B, *, partition="test"):
    rows = [dict(kind="corpus_manifest", schema_version=1)]
    for item, part in ((a, "train"), (b, partition)):
        rows.append(dict(kind="session", session_id=item.key, group_id=item.group,
                         partition=part, frame_count=1, video_sha256=item.sha256))
    rows.append(dict(kind="end", sessions=2))
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


def test_unselected_derivative_bridges_scene_and_bytes_in_any_order():
    a = replace(A, scene="scene1")
    link = Origin("old", "outside", "3" * 64, None, scene="scene1", related_sha256=(B.sha256,))
    report = audit_lineage(io.BytesIO(inventory()), (a, link, B))
    assert report == audit_lineage(io.BytesIO(inventory()), (B, link, a))
    assert report.families[0].members == ("a", "b", "old")
    assert set(report.families[0].holds) == {"partition_overlap", "exposed", "split_group"}
    with pytest.raises(ValueError):
        report.require_isolated()


def test_historical_exposure_and_unknown_do_not_become_unseen():
    prior = Origin("prior", B.group, "4" * 64, None)
    for status, reason in ((True, "exposed"), (None, "unknown_exposure")):
        report = audit_lineage(io.BytesIO(inventory()), (A, B, replace(prior, exposed=status)))
        assert report.families[1].holds == (reason,)
    report = audit_lineage(io.BytesIO(inventory()), (A, B, replace(prior, exposed=False)))
    report.require_isolated()
    assert report.manifest_sha256 == hashlib.sha256(inventory()).hexdigest()


def test_missing_group_target_is_a_hold_and_can_join_two_sources():
    a = replace(A, possible_groups=("outside",))
    b = replace(B, possible_groups=("outside",))
    pair = audit_lineage(io.BytesIO(inventory()), (a, b))
    assert "partition_overlap" in pair.families[0].holds
    with pytest.raises(ValueError):
        audit_lineage(io.BytesIO(inventory()), (a, B)).require_isolated()


def test_dhash_is_a_review_signal_only_with_boundary_at_three():
    a = replace(A, dhash="0" * 16)
    b = replace(B, dhash="0" * 15 + "7")
    report = audit_lineage(io.BytesIO(inventory()), (a, b))
    assert "perceptual_match" in report.families[0].holds
    audit_lineage(io.BytesIO(inventory()), (a, replace(b, dhash="0" * 15 + "f"))).require_isolated()


def test_duplicate_in_same_partition_and_group():
    b = replace(B, sha256=A.sha256, group=A.group)
    result = audit_lineage(io.BytesIO(inventory(b=b, partition="train")), (A, b))
    assert result.families[0].holds == ("duplicate_media",)


@pytest.mark.parametrize("index", [(A,), (A, B, B), (A, replace(B, selected=False)),
                                    (A, replace(B, group="other")), (A, replace(B, sha256=A.sha256))])
def test_binding(index):
    with pytest.raises(ValueError):
        audit_lineage(io.BytesIO(inventory()), index)


def test_bad_footer_and_invalid_history():
    with pytest.raises(ValueError):
        audit_lineage(io.BytesIO(inventory() + b"{}"), (A, B))
    for kwargs in (dict(exposed=0), dict(selected=1), dict(dhash=""), dict(related_sha256=("x",))):
        with pytest.raises(ValueError):
            replace(B, **kwargs)
