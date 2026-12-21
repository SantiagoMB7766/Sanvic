from dataclasses import replace
from random import Random
import hashlib
import io
import json

import pytest

from tools.corpus_lineage import Origin, _DHashIndex, audit_development, audit_lineage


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


def test_perceptual_chain_crosses_all_words_and_duplicates():
    rows = [replace(A, dhash="0" * 16)]
    value = 0
    for i in range(4):
        value ^= sum(1 << (16 * word + i) for word in range(4) if word != i)
        rows.append(Origin(f"h{i}", f"g{i}", f"{i+5:064x}", True, dhash=f"{value:016x}"))
    rows.append(replace(B, dhash=rows[-1].dhash))
    result = audit_lineage(io.BytesIO(inventory()), tuple(reversed(rows)))
    assert result.families[0].members == ("a", "b", "h0", "h1", "h2", "h3")
    assert "perceptual_match" in result.families[0].holds


def references(keys="ab"):
    rows = [dict(kind="manifest", role="reference", schema_version=1)]
    for key in keys:
        objects = [dict(class_id=39, box=[0.1, 0.2, 0.5, 0.6])] if key == "a" else []
        rows.append(dict(kind="frame", session_id=key, frame_index=0, objects=objects))
    rows.append(dict(kind="end", records=len(keys)))
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


def run_dev(stream, authorize, *, part="validation", seal=None):
    return audit_development(
        inventory(partition=part), stream, (A, B), targets=(39,), authorize=authorize,
        annotation_sha256=seal or hashlib.sha256(stream.getvalue()).hexdigest(),
    )


def test_dev_group_support_and_permission_binding():
    calls = []

    def authorize(*args):
        calls.append(args)
        return True

    report = run_dev(io.BytesIO(references()), authorize)
    audit = report["audit"]
    assert calls == [(r, audit["manifest_sha256"], audit["annotation_sha256"]) for r in (A, B, A, B)]
    assert not audit["media_verified"]
    assert report["groups"]["validation"]["per_class"]["39"]["complete_negative_groups"] == 1
    assert report["groups"]["train"]["per_class"]["39"]["complete_positive_groups"] == 1


@pytest.mark.parametrize("decision", [None, 1, False])
def test_denial_precedes_read(decision):
    stream = io.BytesIO(references())
    with pytest.raises(PermissionError):
        run_dev(stream, lambda r, *_: True if r == A else decision)
    assert stream.tell() == 0


def test_reject_test_before_access():
    stream = io.BytesIO(references())
    with pytest.raises(ValueError, match="Development only"):
        run_dev(stream, lambda *_: pytest.fail(), part="test")
    assert stream.tell() == 0


def test_revocation_wrong_seal_and_missing_reference():
    decisions = iter((True, True, True, False))
    with pytest.raises(PermissionError):
        run_dev(io.BytesIO(references()), lambda *_: next(decisions))
    with pytest.raises(ValueError, match="seals"):
        run_dev(io.BytesIO(references()), lambda *_: True, seal="a" * 64)
    with pytest.raises(ValueError, match="Incomplete references"):
        run_dev(io.BytesIO(references("a")), lambda *_: True)


@pytest.mark.parametrize("seed", range(8))
def test_dense_dhash_candidates_match_exhaustive_search(seed):
    rng = Random(seed)
    values = [(rng.getrandbits(48) << 16) | 0x1234 for _ in range(150)]
    # Only the dense word is unchanged; the other three differ by one bit.
    values.append(values[0] ^ ((1 << 16) | (1 << 32) | (1 << 48)))
    for _ in range(80):
        value = rng.choice(values)
        mask = sum(1 << bit for bit in rng.sample(range(64), rng.randrange(1, 6)))
        values.extend((value ^ mask, value, rng.getrandbits(64)))
    rng.shuffle(values)
    index = _DHashIndex()
    previous = {}
    for value in dict.fromkeys(values):
        found = {p for p in index.candidates(value, previous) if (p ^ value).bit_count() <= 3}
        expected = {p for p in previous if (p ^ value).bit_count() <= 3}
        assert found == expected
        previous[value] = str(value)
    assert index.halves is not None


def test_dense_dhash_transitive_family_keeps_review_and_exposure():
    rng = Random(21)
    a = replace(A, dhash="123456789abc1234")
    # Force the dense lookup before the bridge and selected relative.
    history = tuple(
        Origin(f"h{i}", f"g{i}", f"{i+100:064x}", False,
               dhash=f"{(rng.getrandbits(48) << 16) | 0x1234:016x}")
        for i in range(140)
    )
    bridge_value = int(a.dhash, 16) ^ ((1 << 16) | (1 << 32) | (1 << 48))
    bridge = Origin("bridge", "bridge", "f" * 64, None, dhash=f"{bridge_value:016x}")
    b = replace(B, dhash=f"{bridge_value ^ ((1 << 17) | (1 << 33) | (1 << 49)):016x}")
    report = audit_lineage(io.BytesIO(inventory(a=a, b=b)), (a, *history, bridge, b))
    reversed_report = audit_lineage(io.BytesIO(inventory(a=a, b=b)), (b, bridge, *reversed(history), a))
    assert report == reversed_report
    family = next(f for f in report.families if "a" in f.members)
    assert {"a", "b", "bridge"}.issubset(family.members)
    assert family.exposed is True
    assert {"partition_overlap", "exposed", "split_group", "perceptual_match"}.issubset(family.holds)
    with pytest.raises(ValueError):
        report.require_isolated()
