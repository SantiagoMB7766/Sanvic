"""Generated DEV images and simulated custody only."""

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from sanvic.corpus_audit import CorpusSession, audit_corpus
from sanvic.corpus_media import verify_media
from tools import corpus_binding
from tools.corpus_authority import DevAuthority
from tools.corpus_binding import BindingCommitment, CopyEvidence, audit_binding
from tools.corpus_lineage import Origin


def seal(data):
    return sha256(data).hexdigest()


def line(**fields):
    return json.dumps(fields).encode() + b"\n"


@dataclass(frozen=True)
class Lot:
    root: Path
    sessions: tuple[CorpusSession, ...]
    origins: tuple[Origin, ...]
    evidence: tuple[CopyEvidence, ...]
    frames: tuple[bytes, ...]
    paths: tuple[str, ...]

    @property
    def manifest(self):
        return (line(kind="corpus_manifest", schema_version=1)
                + b"".join(line(kind="session", **asdict(s)) for s in self.sessions)
                + line(kind="end", sessions=len(self.sessions)))

    @property
    def index(self):
        return (line(kind="media_index", schema_version=1)
                + b"".join(line(kind="media", session_id=s.session_id, relative_path=p)
                           for s, p in zip(self.sessions, self.paths, strict=True))
                + line(kind="end", sessions=len(self.paths)))

    @property
    def references(self):
        return (line(kind="manifest", role="reference", schema_version=1)
                + b"".join(self.frames) + line(kind="end", records=len(self.frames)))

    def snapshot(self):
        # Independent oracle: no call to the production commitment function.
        rows = []
        for session, origin, row, frame in zip(
            self.sessions, self.origins, self.evidence, self.frames, strict=True,
        ):
            material = ["corpus-binding-v1", asdict(session), asdict(origin), asdict(row), seal(frame)]
            rows.append(seal(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()))
        grant = DevAuthority(
            seal(b"revision"), "operator", "dev_reference_audit", 10, 20,
            seal(self.manifest), seal(self.references), (39,), self.origins[::-1],
            frozenset(o.sha256 for o in self.origins), frozenset(),
        )
        return BindingCommitment(grant, seal(self.index), tuple(rows))

    def run(self, expected, *, stream=None, media=lambda *_: True,
            current=lambda _: True, clock=lambda: 10, prospective=False):
        return audit_binding(
            self.manifest, BytesIO(self.references) if stream is None else stream,
            self.index, self.root, self.evidence, recipient="operator", resolve=lambda: expected,
            current=current, clock=clock, media_authorized=media, prospective=prospective,
        )


@pytest.fixture
def lot(tmp_path):
    sessions, origins, evidence, frames, paths = [], [], [], [], []
    for i, key in enumerate(("still-a", "still-b", "still-c", "still-d")):
        image = np.arange(105, dtype=np.uint8).reshape((5, 7, 3)) + i
        ok, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 0])
        assert ok
        path = tmp_path / f"{key}.png"
        path.write_bytes(data.tobytes())
        paths.append(path.name)
        group = f"group{i}"
        copy = seal(data)
        sessions.append(CorpusSession(key, group, "train" if i < 2 else "validation", copy, 1))
        original, alternate = seal(f"source{i}".encode()), seal(f"alias{i}".encode())
        origins.append(Origin(key, group, copy, True, True, (original, alternate)))
        evidence.append(CopyEvidence(
            key, f"v{i}", original, 7, 5, seal(image.tobytes()),
            *(seal(f"{name}{i}".encode()) for name in ("geometry", "permission", "recipe", "log")),
        ))
        boxes = [] if i == 3 else [
            dict(class_id=39, box=[0.1, 0.1, 0.6 + i / 10, 0.6]),
            dict(class_id=40, box=[0.2, 0.3, 0.9, 0.9]),
        ]
        frames.append(line(kind="frame", session_id=key, frame_index=0, objects=boxes))
    return Lot(tmp_path, tuple(sessions), tuple(origins), tuple(evidence), tuple(frames), tuple(paths))


def forbidden(*_):
    pytest.fail("Media access was not expected")


def test_complete_binding_keeps_native_totals_and_no_private_rows(lot):
    expected = lot.snapshot()
    result = lot.run(expected)
    assert result["rows_bound"] == 4
    assert result["audit"] == audit_corpus(BytesIO(lot.manifest), BytesIO(lot.references))
    native = verify_media(BytesIO(lot.manifest), BytesIO(lot.index), lot.root)
    assert result["media"]["partitions"] == native["partitions"]
    assert result["media"]["media_bytes_verified"]
    assert result["groups"]["validation"]["per_class"]["39"]["complete_negative_groups"] == 1
    assert not any(result[k] for k in (
        "rights_verified", "human_review_verified", "group_independence_verified",
    ))
    report = json.dumps(result)
    for value in (str(lot.root), lot.sessions[0].session_id, lot.sessions[0].video_sha256,
                  lot.evidence[0].pixels_sha256, expected.rows[0]):
        assert value not in report


def test_same_copy_as_original_jpeg_requires_decoded_dimensions(lot):
    image = np.full((6, 8, 3), 127, dtype=np.uint8)
    path = lot.root / "source.jpg"
    assert cv2.imwrite(str(path), image)
    copy = seal(path.read_bytes())
    row = replace(lot.evidence[0], original_sha256=copy, width=8, height=6,
                  pixels_sha256=seal(image.tobytes()))
    single = Lot(lot.root, (replace(lot.sessions[0], video_sha256=copy),),
                 (replace(lot.origins[0], sha256=copy, related_sha256=()),),
                 (row,), lot.frames[:1], (path.name,))
    assert single.run(single.snapshot())["rows_bound"] == 1
    wrong = replace(single, evidence=(replace(row, width=6, height=8),))
    with pytest.raises(ValueError, match="dimensions"):
        wrong.run(wrong.snapshot())


@pytest.mark.parametrize("change", [
    "copy", "version", "original", "geometry_sha256", "permission_sha256", "recipe_sha256",
    "exposure_sha256", "exposed", "group", "partition", "labels", "box", "line_ending",
])
def test_same_keys_and_totals_fresh_file_seals_still_need_independent_rows(lot, change):
    expected = lot.snapshot()
    a, b, c, d = lot.sessions
    oa, ob, oc, od = lot.origins
    ea, eb, ec, ed = lot.evidence
    if change == "copy":
        changed = replace(
            lot, sessions=(replace(a, video_sha256=ob.sha256), replace(b, video_sha256=oa.sha256), c, d),
            origins=(replace(oa, sha256=ob.sha256), replace(ob, sha256=oa.sha256), oc, od),
            evidence=(replace(ea, pixels_sha256=eb.pixels_sha256),
                      replace(eb, pixels_sha256=ea.pixels_sha256), ec, ed),
            paths=(lot.paths[1], lot.paths[0], *lot.paths[2:]),
        )
    elif change == "group":
        changed = replace(
            lot, sessions=(replace(a, group_id=b.group_id), replace(b, group_id=a.group_id), c, d),
            origins=(replace(oa, group=ob.group), replace(ob, group=oa.group), oc, od),
        )
    elif change == "partition":
        changed = replace(lot, sessions=(
            replace(a, partition=c.partition), b, replace(c, partition=a.partition), d,
        ))
    elif change in ("labels", "box", "line_ending"):
        first = json.loads(lot.frames[0])
        if change == "labels":
            first["objects"][0]["class_id"], first["objects"][1]["class_id"] = 40, 39
        if change == "box":
            first["objects"][0]["box"][0] = 0.11
        raw = line(**first)
        if change == "line_ending":
            raw = raw.replace(b"\n", b"\r\n")
        changed = replace(lot, frames=(raw, *lot.frames[1:]))
    elif change == "exposed":
        changed = replace(lot, origins=(replace(oa, exposed=None), ob, oc, od))
    elif change == "original":
        changed = replace(lot, evidence=(replace(ea, original_sha256=oa.related_sha256[1]), eb, ec, ed))
    else:
        changed = replace(lot, evidence=(
            replace(ea, **{change: getattr(eb, change)}),
            replace(eb, **{change: getattr(ea, change)}), ec, ed,
        ))
    # Even coherent replacement inventories pass the underlying structural checks.
    before = lot.run(expected)
    fresh = changed.snapshot()
    after = changed.run(fresh)
    assert [s.session_id for s in lot.sessions] == [s.session_id for s in changed.sessions]
    for section in ("audit", "media"):
        assert before[section]["partitions"] == after[section]["partitions"]
    with pytest.raises(ValueError, match="row commitment"):
        changed.run(replace(fresh, rows=expected.rows), media=forbidden)


def test_link_to_original_is_required_even_with_matching_pins(lot):
    row = replace(lot.evidence[0], original_sha256=seal(b"not in history"))
    changed = replace(lot, evidence=(row, *lot.evidence[1:]))
    with pytest.raises(ValueError, match="Original"):
        changed.run(changed.snapshot(), media=forbidden)


@pytest.mark.parametrize("change", ["test", "group", "digest", "historical_bridge", "withheld"])
def test_lineage_and_dev_rejections_precede_any_reference_or_media_read(lot, change):
    a, b, c, d = lot.sessions
    if change == "test":
        lot = replace(lot, sessions=(a, b, c, replace(d, partition="test")),
                      origins=(*lot.origins[:3], replace(lot.origins[3], exposed=False)))
    elif change == "group":
        lot = replace(lot, sessions=(a, b, replace(c, group_id=a.group_id), d))
    elif change == "digest":
        lot = replace(lot, sessions=(a, replace(b, video_sha256=a.video_sha256), c, d))
    expected = lot.snapshot()
    if change in ("historical_bridge", "withheld"):
        link = Origin("old", "outside", seal(b"old"), None,
                      related_sha256=(lot.evidence[0].original_sha256,))
        if change == "historical_bridge":
            link = replace(link, group=c.group_id)
        grant = replace(expected.authority, origins=(*expected.authority.origins, link),
                        withheld_copies=frozenset({link.sha256} if change == "withheld" else ()))
        expected = replace(expected, authority=grant)
    stream = BytesIO(lot.references)
    with pytest.raises(PermissionError if change == "withheld" else ValueError):
        lot.run(expected, stream=stream, media=forbidden)
    assert stream.tell() == 0


def test_index_pinned_before_reads_and_incomplete_references_never_reach_media(lot):
    plan = lot.snapshot()
    stream = BytesIO(lot.references)
    with pytest.raises(ValueError, match="Unbound"):
        replace(lot, paths=lot.paths[::-1]).run(plan, stream=stream, media=forbidden)
    assert stream.tell() == 0
    for raw in (replace(lot, frames=lot.frames[:-1]).references, lot.references + b"{}"):
        grant = replace(plan.authority, annotation_sha256=seal(raw))
        with pytest.raises(ValueError):
            lot.run(replace(plan, authority=grant), stream=BytesIO(raw), media=forbidden)


@pytest.mark.parametrize("decision", [None, False, 1])
def test_reference_authority_never_implies_media_permission(lot, decision):
    with pytest.raises(PermissionError):
        replace(lot, root=lot.root / "missing").run(lot.snapshot(), media=lambda *_: decision)


@pytest.mark.parametrize("change", ["revoke", "expired", "backwards", "media_revoked"])
def test_freshness_between_media_files(lot, change, monkeypatch):
    from sanvic import corpus_media

    expected = lot.snapshot()
    reads = []
    original = corpus_media._hash_local

    def observe(*args):
        result = original(*args)
        reads.append(args[1])
        return result

    monkeypatch.setattr(corpus_media, "_hash_local", observe)

    def media(plan, operator, root):
        assert (plan, operator, root) == (expected, "operator", lot.root)
        return not reads or change != "media_revoked"

    def clock():
        return {"expired": 20, "backwards": 11}.get(change, 12) if reads else 12

    with pytest.raises(PermissionError):
        lot.run(expected, media=media, clock=clock, current=lambda _: not reads or change != "revoke")
    assert reads == [lot.paths[0]]


def test_replacement_after_byte_audit_stops_before_decode(lot, monkeypatch):
    def swap(*args, **kwargs):
        report = verify_media(*args, **kwargs)
        (lot.root / lot.paths[0]).write_bytes((lot.root / lot.paths[1]).read_bytes())
        return report

    monkeypatch.setattr(corpus_binding, "verify_media", swap)
    monkeypatch.setattr(corpus_binding, "_decode_image", forbidden)
    with pytest.raises(ValueError, match="SHA-256"):
        lot.run(lot.snapshot())


def test_withdrawal_during_last_decode_blocks_release(lot, monkeypatch):
    decoder = corpus_binding._decode_image
    decoded = []

    def observe(payload):
        decoded.append(seal(payload))
        return decoder(payload)

    monkeypatch.setattr(corpus_binding, "_decode_image", observe)
    with pytest.raises(PermissionError):
        lot.run(lot.snapshot(), media=lambda *_: len(decoded) < len(lot.sessions))
    assert decoded == [session.video_sha256 for session in lot.sessions]


@pytest.mark.parametrize("change", ["width", "pixels", "reencoded"])
def test_matching_documents_still_require_actual_geometry_and_unique_pixels(lot, change):
    row = lot.evidence[0]
    if change == "reencoded":
        duplicate = np.arange(105, dtype=np.uint8).reshape((5, 7, 3)) + 1
        assert cv2.imwrite(str(lot.root / lot.paths[0]), duplicate, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        new = seal((lot.root / lot.paths[0]).read_bytes())
        assert new != lot.sessions[1].video_sha256
        lot = replace(lot, sessions=(replace(lot.sessions[0], video_sha256=new), *lot.sessions[1:]),
                      origins=(replace(lot.origins[0], sha256=new), *lot.origins[1:]))
    row = (replace(row, width=8) if change == "width"
           else replace(row, pixels_sha256=lot.evidence[1].pixels_sha256))
    lot = replace(lot, evidence=(row, *lot.evidence[1:]))
    with pytest.raises(ValueError, match={"width": "dimensions", "pixels": "pixels",
                                         "reencoded": "Duplicate decoded"}[change]):
        lot.run(lot.snapshot())


def test_missing_evidence_and_untyped_values_fail_closed(lot):
    expected = lot.snapshot()
    for fields in (dict(version=""), dict(width=True), dict(height=0), dict(permission_sha256=None),
                   dict(recipe_sha256=""), dict(exposure_sha256="A" * 64)):
        with pytest.raises(ValueError):
            replace(lot.evidence[0], **fields)
    with pytest.raises(ValueError):
        replace(expected, rows=expected.rows[:-1])
    for evidence in (lot.evidence[:-1], (lot.evidence[1], *lot.evidence[1:])):
        with pytest.raises(ValueError):
            replace(lot, evidence=evidence).run(expected, media=forbidden)


def prospective_lot(lot):
    return replace(
        lot,
        sessions=tuple(replace(s, partition="validation") for s in lot.sessions),
        origins=tuple(replace(o, exposed=False) for o in lot.origins),
    )


def test_prospective_binding_keeps_independent_row_commitments_and_media(lot):
    selected = prospective_lot(lot)
    report = selected.run(selected.snapshot(), prospective=True)
    assert report["rows_bound"] == 4
    assert report["media"]["media_bytes_verified"]
    assert report["prospective_lineage"] == {
        "declared_unexposed_families": 4, "group_independence_verified": False,
    }
    assert not report["rights_verified"]
    assert not report["human_review_verified"]
    assert not report["group_independence_verified"]


def test_prospective_binding_rejects_train_before_references_and_media(lot):
    stream = BytesIO(lot.references)
    with pytest.raises(ValueError, match="validation-only"):
        lot.run(lot.snapshot(), stream=stream, media=forbidden, prospective=True)
    assert stream.tell() == 0


def test_prospective_binding_rejects_unknown_exposure_before_references_and_media(lot):
    selected = prospective_lot(lot)
    selected = replace(selected, origins=(replace(selected.origins[0], exposed=None), *selected.origins[1:]))
    stream = BytesIO(selected.references)
    with pytest.raises(PermissionError, match="declared unexposed"):
        selected.run(selected.snapshot(), stream=stream, media=forbidden, prospective=True)
    assert stream.tell() == 0
