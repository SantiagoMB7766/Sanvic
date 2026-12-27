"""Binding checks for already adjudicated, generated TRAIN stills."""

from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO, StringIO
from itertools import product
import json

import pytest

from sanvic.corpus_group_support import audit_group_support
from sanvic.cvat_collection import convert_collection
from sanvic.object_dataset import FrameReader
from tools.bottle_handoff import Corpus, prepare
from tools.bottle_reference import BottleDecision, ReferenceScope, build_reference
from tools.corpus_binding import CopyEvidence
from tools.corpus_lineage import Origin


def _sha(data):
    return sha256(data).hexdigest()


def _pin(obj):
    return _sha(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def _lines(rows):
    return b"".join(json.dumps(r, sort_keys=True, separators=(",", ":")).encode() + b"\n"
                    for r in rows)


def _example(states=("positive", "negative", "gap"), partition="train"):
    manifest = [dict(kind="corpus_manifest", schema_version=1)]
    index = [dict(kind="media_index", schema_version=1)]
    provenance = [dict(kind="image_preparation", schema_version=1,
                       source_manifest_sha256=_pin("m"), source_index_sha256=_pin("i"))]
    schedule, decisions, origins = [], [], []
    for i, status in enumerate(states):
        key, group = f"s{i:04d}", f"group{i//2}"
        w, h = 21 + i, 13 + i
        png, source, pixels = (_pin([i, name]) for name in ("png", "source", "bgr"))
        manifest.append(dict(kind="session", session_id=key, partition=partition, group_id=group,
                             video_sha256=png, frame_count=1))
        index.append(dict(kind="media", session_id=key, relative_path=f"images/frame_{i:012d}.png"))
        provenance.append(dict(kind="image", session_id=key, source_sha256=source,
                               png_sha256=png, source_size=[w, h], png_size=[w, h]))
        schedule.append(dict(key=[key, 0], pixels=pixels, width=w, height=h, pts_ns=None,
                             rejected=None, conditions=["generated"]))
        copy = CopyEvidence(key, "v2", source, w, h, pixels, _pin(["geometry", i]),
                            _pin(["grant", i]), _pin(["recipe", i]), _pin(["exposure", i]))
        boxes = ((0, 0, 1, h), (4, 5, w, h)) if status == "positive" else ()
        decisions.append(BottleDecision(copy, _pin(["review", i]), _pin(["decision", i]),
                                        status, boxes))
        origins.append(Origin(key, group, png, True, True, (source,)))
    origins.append(Origin("related", "group0", _pin("relative"), True))
    end = dict(kind="end", sessions=len(states))
    data = (_lines(manifest + [end]), _lines(index + [end]), _lines(provenance + [end]),
            _lines(schedule))
    scope = ReferenceScope("operator", 10, 20, *map(_sha, data), tuple(decisions), tuple(origins),
                           frozenset())
    return scope, data


def _build(scope, data, **kw):
    callbacks = dict(recipient="operator", resolve=lambda: scope,
                     current=lambda pin: pin == scope.commitment(), clock=lambda: 12)
    callbacks.update(kw)
    return build_reference(*data, **callbacks)


def _cvat(states, data):
    selected = [(i, s) for i, s in enumerate(states) if s != "gap"]
    xml = [f'<annotations><version>1.1</version><meta><task><size>{len(selected)}</size>'
           '<mode>annotation</mode><flipped>False</flipped></task></meta>']
    for i, status in selected:
        xml.append(f'<image id="{99-i}" name="frame_{i:012d}.png" width="{21+i}" height="{13+i}">')
        if status == "positive":
            xml.extend([f'<box label="bottle" xtl="0" ytl="0" xbr="1" ybr="{13+i}" occluded="0"/>',
                        f'<box label="bottle" xtl="4" ytl="5" xbr="{21+i}" ybr="{13+i}" occluded="0"/>'])
        xml.append("</image>")
    xml.append("</annotations>")
    result = StringIO()
    convert_collection(BytesIO("".join(xml).encode()), result, BytesIO(data[0]),
                       class_map={"bottle": 39}, reviewed=True, provenance=BytesIO(data[2]))
    return list(FrameReader(BytesIO(result.getvalue().encode()), "reference"))


@pytest.mark.parametrize("states", list(product(("positive", "negative", "gap"), repeat=3)))
def test_all_coverage_patterns_against_cvat_and_group_support(states):
    scope, data = _example(states)
    ref = _build(scope, data)
    frames = list(FrameReader(BytesIO(ref), "reference"))
    assert [f.key for f in frames] == [(f"s{i:04d}", 0) for i, s in enumerate(states) if s != "gap"]
    assert sum(not f.reference for f in frames) == states.count("negative")
    if frames:
        assert frames == _cvat(states, data)
    report = audit_group_support(BytesIO(data[0]), BytesIO(ref), (39,))
    counts = report["partitions"]["train"]["per_class"]["39"]
    expected = {key: 0 for key in counts}
    for group in (states[:2], states[2:]):
        if "gap" in group:
            category = "incomplete_positive_groups" if "positive" in group else "unknown_groups"
        else:
            category = "complete_positive_groups" if "positive" in group else "complete_negative_groups"
        expected[category] += 1
    assert counts == expected


@pytest.mark.parametrize("gap", [True, False])
def test_only_complete_reference_reaches_the_handoff_plan(tmp_path, gap):
    scope, data = _example(("positive", "negative", "gap" if gap else "negative"))
    ref = _build(scope, data)
    for name, body in zip(("manifest", "index", "provenance", "schedule", "ref"),
                         (*data, ref), strict=True):
        (tmp_path / name).write_bytes(body)
    corpus = Corpus("train", *(tmp_path / name for name in ("manifest", "index", "provenance", "ref")))
    env = dict(python="3.12.0", numpy="2.0.0", opencv="4.10.0", os="os", architecture="cpu",
               opencv_threads_reported=1, opencl=False)
    kwargs = dict(schedule=tmp_path / "schedule", revision="d" * 40, environment=env)
    if gap:
        with pytest.raises(ValueError):
            prepare(corpus, **kwargs)
    else:
        plan = prepare(corpus, **kwargs)
        assert plan["frames"] == 3 and plan["groups"] == 2
        assert plan["metadata"]["reference_sha256"] == _sha(ref)
        assert plan["admissions_sha256"] == _sha(data[3])


def test_external_commitment_covers_each_decision_and_unselected_relatives():
    scope, data = _example()
    first, *rest = scope.decisions
    expected = _pin([
        "train-bottle-reference-v1", "operator", 10, 20, *map(_sha, data),
        [_pin(asdict(d)) for d in scope.decisions], [_pin(asdict(o)) for o in scope.origins], [],
    ])
    assert scope.commitment() == expected
    variants = [replace(scope, valid_until=21), replace(scope, valid_from=9),
                replace(scope, origins=scope.origins[:-1])]
    for changes in (dict(status="negative", boxes=()), dict(ruling_sha256=_pin(7)),
                    dict(review_sha256=_pin(9)), dict(boxes=first.boxes[::-1]),
                    dict(copy=replace(first.copy, version="v3"))):
        variants.append(replace(scope, decisions=(replace(first, **changes), *rest)))
    for variant in variants:
        with pytest.raises(PermissionError):
            _build(variant, data, current=lambda pin: pin == expected)


def test_authority_withdrawal_and_clock_rollback_at_each_boundary():
    scope, data = _example()
    trace = []
    _build(scope, data, current=lambda pin: trace.append(pin) is None)
    assert len(trace) >= 5 and set(trace) == {scope.commitment()}
    for i in range(len(trace)):
        ok = iter([True] * i + [False])
        with pytest.raises(PermissionError):
            _build(scope, data, current=lambda pin: next(ok))
        times = iter([15] * i + [14 if i else 9])
        with pytest.raises(PermissionError):
            _build(scope, data, clock=lambda: next(times))
    for changes in (dict(recipient="else"), dict(resolve=lambda: None), dict(current=lambda pin: 1),
                    dict(clock=lambda: 20), dict(clock=lambda: 11.0)):
        with pytest.raises(PermissionError):
            _build(scope, data, **changes)
    with pytest.raises(PermissionError):
        _build(replace(scope, withheld_keys=frozenset({"related"})), data)


@pytest.mark.parametrize("partition", ["validation", "test"])
def test_refuse_other_partitions_even_with_consistent_commitment(partition):
    with pytest.raises(ValueError):
        _build(*_example(partition=partition))


@pytest.mark.parametrize("i", range(4))
def test_every_inventory_requires_external_seal_and_strict_closure(i):
    scope, data = _example()
    changed = list(data)
    changed[i] += b"\n"
    with pytest.raises(ValueError, match="Unbound"):
        _build(scope, changed)
    field = ("manifest_sha256", "media_index_sha256", "provenance_sha256", "schedule_sha256")[i]
    with pytest.raises(ValueError):
        _build(replace(scope, **{field: _sha(changed[i])}), changed)


@pytest.mark.parametrize("i,key,value", [
    (0, "group_id", "new"), (1, "relative_path", "other.png"), (2, "source_size", [22, 13]),
    (2, "source_sha256", "b" * 64), (3, "pixels", "a" * 64), (3, "width", 20),
    (3, "key", ["s0000", False]),
])
def test_unbound_native_metadata_even_when_individually_pinned(i, key, value):
    scope, data = _example()
    changed = list(data)
    rows = list(map(json.loads, changed[i].splitlines()))
    rows[0 if i == 3 else 1][key] = value
    changed[i] = _lines(rows)
    field = ("manifest_sha256", "media_index_sha256", "provenance_sha256", "schedule_sha256")[i]
    with pytest.raises(ValueError):
        _build(replace(scope, **{field: _sha(changed[i])}), changed)


def test_reject_reordering_gaps_not_declared_and_missing_or_split_ancestors():
    scope, data = _example()
    first, *rest = scope.origins
    for changes in (dict(decisions=scope.decisions[::-1]), dict(decisions=scope.decisions[:-1]),
                    dict(origins=(replace(first, related_sha256=()), *rest)),
                    dict(origins=(replace(first, related_sha256=(
                         *first.related_sha256, rest[1].sha256)), *rest))):
        with pytest.raises(ValueError):
            _build(replace(scope, **changes), data)


@pytest.mark.parametrize("repeat", ["copy", "pixels"])
def test_distinct_prepared_pngs_cannot_reuse_one_review_in_the_same_group(repeat):
    scope, data = _example(("positive", "negative"))
    first, second = scope.decisions
    a, b, relative = scope.origins
    provenance = list(map(json.loads, data[2].splitlines()))
    native = list(map(json.loads, data[3].splitlines()))
    if repeat == "copy":
        source = first.copy.original_sha256
        copy = replace(second.copy, original_sha256=source)
        provenance[2]["source_sha256"] = source
        b = replace(b, related_sha256=(source,))
    else:
        copy = replace(second.copy, width=21, height=13, pixels_sha256=first.copy.pixels_sha256)
        provenance[2].update(source_size=[21, 13], png_size=[21, 13])
        native[1].update(width=21, height=13, pixels=first.copy.pixels_sha256)
    data = (*data[:2], _lines(provenance), _lines(native))
    changed = replace(scope, decisions=(first, replace(second, copy=copy)), origins=(a, b, relative),
                      provenance_sha256=_sha(data[2]), schedule_sha256=_sha(data[3]))
    with pytest.raises(ValueError, match="repeated"):
        _build(changed, data)


def test_transitive_withdrawal_and_unrelated_hold():
    scope, data = _example()
    bridge = Origin("bridge", "group0", _pin("old"), True, related_sha256=(_pin("parent"),))
    parent = Origin("parent", "old-family", _pin("parent"), True)
    scope = replace(scope, origins=(*scope.origins, parent), withheld_keys=frozenset({"parent"}))
    assert _build(scope, data)
    with pytest.raises(PermissionError, match="Withheld"):
        _build(replace(scope, origins=(*scope.origins, bridge)), data)


def test_aggregate_limit_and_full_edge_roundtrip():
    scope, data = _example(("positive",) * 40)
    boxes = tuple((x, y, x + 1, y + 1)
                  for y in range(13) for x in range(21)) + tuple(
                      (x, y, x + 2, y + 1) for y in range(13) for x in range(20))[:227]
    assert len(boxes) == 500
    decisions = tuple(replace(d, boxes=boxes) for d in scope.decisions)
    scope = replace(scope, decisions=decisions)
    auth = scope.commitment()
    ref = _build(scope, data, current=lambda pin: pin == auth)
    frames = list(FrameReader(BytesIO(ref), "reference"))
    assert len(frames) == 40
    for frame, decision in zip(frames, decisions, strict=True):
        w, h = decision.copy.width, decision.copy.height
        assert [(round(o.box.x1 * w), round(o.box.y1 * h), round(o.box.x2 * w), round(o.box.y2 * h))
                for o in frame.reference] == list(boxes)
    with pytest.raises(ValueError):
        extra = replace(decisions[-1], boxes=boxes[:1], review_sha256=_pin("extra-review"),
                        ruling_sha256=_pin("extra-ruling"))
        replace(scope, decisions=(*decisions, extra))


@pytest.mark.parametrize("field", ["review_sha256", "ruling_sha256"])
def test_each_review_and_ruling_must_identify_a_single_position(field):
    scope, _ = _example(("negative", "negative"))
    a, b = scope.decisions
    with pytest.raises(ValueError):
        replace(scope, decisions=(a, replace(b, **{field: getattr(a, field)})))


@pytest.mark.parametrize("changes", [
    dict(status="negative"), dict(status="gap"), dict(status="partial"), dict(boxes=()),
    dict(boxes=[]), dict(boxes=((1, 0, 1, 2),)), dict(boxes=((True, 1, 2, 3),)),
    dict(boxes=((.5, 1, 2, 3),)), dict(boxes=((0, 0, 22, 13),)),
    dict(boxes=((0, 0, 2, 3),) * 2), dict(boxes=((0, 0, 2, 3),) * 501),
    dict(review_sha256="bad"), dict(ruling_sha256=None),
])
def test_reject_bad_rulings(changes):
    scope, _ = _example()
    with pytest.raises(ValueError):
        replace(scope.decisions[0], **changes)


@pytest.mark.parametrize("changes", [
    dict(recipient=" a"), dict(valid_from=True), dict(valid_until=10), dict(decisions=()),
    dict(origins=[]), dict(withheld_keys={"related"}), dict(withheld_keys=frozenset({"other"})),
    dict(schedule_sha256="bad"),
])
def test_reject_invalid_scope(changes):
    scope, _ = _example()
    with pytest.raises(ValueError):
        replace(scope, **changes)
