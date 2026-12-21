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


def run(stream, grant=GRANT, *, clock=lambda: 10, current=lambda _: True, manifest=MANIFEST):
    return audit_authorized_dev(manifest, stream, recipient="operator", resolve=lambda: grant,
                                current=current, clock=clock)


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
