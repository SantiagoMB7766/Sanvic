from dataclasses import replace
from hashlib import sha256
from io import BytesIO

import pytest

from sanvic.corpus_group_support import audit_group_support
from tools.corpus_authority import DevAuthority, audit_authorized_dev
from tools.corpus_lineage import Origin

COPY = "1" * 64
OLD = "2" * 64
DERIVED = "3" * 64
MANIFEST = (
    '{"kind":"corpus_manifest","schema_version":1}\n'
    '{"kind":"session","session_id":"a","group_id":"g","partition":"train",'
    '"frame_count":1,"video_sha256":"' + COPY + '"}\n'
    '{"kind":"end","sessions":1}\n'
).encode()
REF = (b'{"kind":"manifest","role":"reference","schema_version":1}\n'
       b'{"kind":"frame","session_id":"a","frame_index":0,"objects":[]}\n'
       b'{"kind":"end","records":1}\n')
A = Origin("a", "g", COPY, True, True)
B = Origin("b", "h", OLD, None, related_sha256=(DERIVED,))
GRANT = DevAuthority(
    "a" * 64, "operator", "dev_reference_audit", 10, 20, sha256(MANIFEST).hexdigest(),
    sha256(REF).hexdigest(), (39,), (A, B), frozenset({COPY}), frozenset({DERIVED}),
)


def run(stream, grant=GRANT, *, clock=lambda: 10, current=lambda _: True, manifest=MANIFEST,
        prospective=False):
    return audit_authorized_dev(manifest, stream, recipient="operator", resolve=lambda: grant,
                                current=current, clock=clock, prospective=prospective)


def test_same_support_and_external_revision_every_time():
    revisions = []
    actual = run(BytesIO(REF), current=lambda revision: revisions.append(revision) is None)
    expected = audit_group_support(BytesIO(MANIFEST), BytesIO(REF), (39,))
    assert actual["groups"] == expected["partitions"]
    assert revisions == [GRANT.record_sha256] * 10
    assert not actual["audit"]["media_verified"]


@pytest.mark.parametrize("grant", [
    None, replace(GRANT, recipient="other"), replace(GRANT, permitted_copies=frozenset()),
    replace(GRANT, withheld_copies=frozenset({COPY})), replace(GRANT, origins=(A,)),
    replace(GRANT, manifest_sha256="b" * 64),
    replace(GRANT, origins=(A, B, Origin("c", "g", "4" * 64, None, related_sha256=(OLD,)))),
])
def test_unbound_authority_or_indirect_hold_before_read(grant):
    stream = BytesIO(REF)
    with pytest.raises(PermissionError):
        run(stream, grant)
    assert stream.tell() == 0


@pytest.mark.parametrize("point", range(10))
def test_withdrawal_even_during_footer_or_before_release(point):
    decisions = iter([True] * point + [False])
    stream = BytesIO(REF)
    with pytest.raises(PermissionError):
        run(stream, current=lambda _: next(decisions))
    assert stream.tell() == sum(map(len, REF.splitlines(keepends=True)[:point // 2]))


@pytest.mark.parametrize("times", [[9], [20], [True], [10, 19, 18], [10, 10, 20]])
def test_clock_stops_before_next_line(times):
    stream = BytesIO(REF)
    with pytest.raises(PermissionError):
        run(stream, clock=iter(times).__next__)
    assert stream.tell() <= len(REF.splitlines(keepends=True)[0])


@pytest.mark.parametrize("changes", [
    dict(purpose="annotation"), dict(valid_until=10), dict(valid_from=True),
    dict(permitted_copies={COPY}), dict(withheld_copies=frozenset({"bad"})),
    dict(record_sha256=None), dict(origins=[A, B]),
])
def test_reject_invalid_authority(changes):
    with pytest.raises(ValueError):
        replace(GRANT, **changes)


def test_sealed_test_still_denied_and_mutation_detected():
    manifest = MANIFEST.replace(b"train", b"test")
    grant = replace(GRANT, manifest_sha256=sha256(manifest).hexdigest(),
                    origins=(replace(A, exposed=False), B))
    stream = BytesIO(REF)
    with pytest.raises(ValueError, match="Development only"):
        run(stream, grant, manifest=manifest)
    assert stream.tell() == 0
    with pytest.raises(ValueError, match="seals"):
        run(BytesIO(REF.replace(b'[]', b'[ ]')))


def test_grant_for_original_or_superset_does_not_cover_copy():
    for copies in ({OLD}, {OLD, COPY}):
        stream = BytesIO(REF)
        with pytest.raises(PermissionError, match="exact selection"):
            run(stream, replace(GRANT, permitted_copies=frozenset(copies)))
        assert stream.tell() == 0


def test_unselected_history_cannot_be_removed_by_manifest():
    stream = BytesIO(REF)
    grant = replace(GRANT, origins=(A, replace(B, group=A.group)))
    with pytest.raises(PermissionError, match="withheld origin"):
        run(stream, grant)
    assert stream.tell() == 0



PROSPECTIVE_MANIFEST = MANIFEST.replace(b'"train"', b'"validation"')
PROSPECTIVE_ORIGIN = replace(A, exposed=False)
PROSPECTIVE_GRANT = replace(
    GRANT, manifest_sha256=sha256(PROSPECTIVE_MANIFEST).hexdigest(),
    origins=(PROSPECTIVE_ORIGIN, B),
)


def run_prospective(stream, grant=PROSPECTIVE_GRANT, **kwargs):
    return run(stream, grant, manifest=PROSPECTIVE_MANIFEST, prospective=True, **kwargs)


def test_prospective_dev_uses_existing_guard_and_aggregates():
    calls = []
    report = run_prospective(BytesIO(REF), current=lambda revision: calls.append(revision) is None)
    ordinary = run(BytesIO(REF), PROSPECTIVE_GRANT, manifest=PROSPECTIVE_MANIFEST)
    assert report.pop("prospective_lineage") == {
        "declared_unexposed_families": 1, "group_independence_verified": False,
    }
    assert report == ordinary
    assert calls == [PROSPECTIVE_GRANT.record_sha256] * 10


def test_prospective_dev_rejects_train_before_reference_read():
    stream = BytesIO(REF)
    grant = replace(GRANT, origins=(PROSPECTIVE_ORIGIN, B))
    with pytest.raises(ValueError, match="validation-only"):
        run(stream, grant, prospective=True)
    assert stream.tell() == 0


@pytest.mark.parametrize("exposed", [True, None])
@pytest.mark.parametrize("historical", [True, False])
def test_prospective_dev_rejects_exposure_through_family_before_read(exposed, historical):
    origin = PROSPECTIVE_ORIGIN if historical else replace(PROSPECTIVE_ORIGIN, exposed=exposed)
    history = (Origin("c", "g", "4" * 64, exposed),) if historical else ()
    grant = replace(PROSPECTIVE_GRANT, origins=(origin, B, *history))
    stream = BytesIO(REF)
    with pytest.raises(PermissionError, match="declared unexposed"):
        run_prospective(stream, grant)
    assert stream.tell() == 0


def test_prospective_dev_does_not_ignore_withheld_unexposed_relatives():
    historical = replace(B, group=PROSPECTIVE_ORIGIN.group, exposed=False)
    grant = replace(PROSPECTIVE_GRANT, origins=(PROSPECTIVE_ORIGIN, historical))
    stream = BytesIO(REF)
    with pytest.raises(PermissionError, match="withheld origin"):
        run_prospective(stream, grant)
    assert stream.tell() == 0


@pytest.mark.parametrize("link", ["digest", "scene", "group"])
def test_prospective_dev_rejects_transitive_development_exposure(link):
    origin = PROSPECTIVE_ORIGIN
    bridge = Origin("c", "g", "4" * 64, False)
    prior = Origin("d", "unselected", "5" * 64, True)
    if link == "digest":
        bridge = replace(bridge, related_sha256=(prior.sha256,))
    elif link == "scene":
        bridge = replace(bridge, scene="same-scene")
        prior = replace(prior, scene="same-scene")
    else:
        prior = replace(prior, group=bridge.group)
    grant = replace(PROSPECTIVE_GRANT, origins=(origin, B, bridge, prior))
    stream = BytesIO(REF)
    with pytest.raises(PermissionError, match="declared unexposed"):
        run_prospective(stream, grant)
    assert stream.tell() == 0


@pytest.mark.parametrize("mode", [None, 0, 1, "true"])
def test_prospective_mode_is_strictly_boolean(mode):
    stream = BytesIO(REF)
    with pytest.raises(ValueError, match="prospective DEV mode"):
        run(stream, PROSPECTIVE_GRANT, manifest=PROSPECTIVE_MANIFEST, prospective=mode)
    assert stream.tell() == 0


@pytest.mark.parametrize("point", range(10))
def test_prospective_mode_keeps_live_revocation(point):
    decisions = iter([True] * point + [False])
    stream = BytesIO(REF)
    with pytest.raises(PermissionError):
        run_prospective(stream, current=lambda _: next(decisions))
    assert stream.tell() == sum(map(len, REF.splitlines(keepends=True)[:point // 2]))
