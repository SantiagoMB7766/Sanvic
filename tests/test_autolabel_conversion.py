"""Generated assisted TRAIN exports. All inventories, permissions and rulings are fixtures."""

from dataclasses import asdict, replace
from fractions import Fraction
from io import BytesIO
from itertools import product
import json

import pytest

from sanvic.detection import COCO_LABELS
from sanvic.object_dataset import FrameReader
from tools.autolabel import conversion
from tools.autolabel.conversion import ConversionScope, convert, export_reference, review_commitments
from test_bottle_reference import _build, _cvat, _example, _lines, _pin, _sha


P, N, G = "positive", "negative", "gap"


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False).encode()


def _bind(scope, review):
    pins = review_commitments(review)
    return replace(scope, decisions=tuple(
        replace(d, review_sha256=pin) for d, pin in zip(scope.decisions, pins, strict=True)
    ))


def _fixture(states=(P, N, G)):
    scope, data = _example(states)
    origins = list(scope.origins)
    items = []
    for i, d in enumerate(scope.decisions):
        copy, origin = d.copy, origins[i]
        source = _pin(["video", origin.group])
        raw = _pin(["native", i])
        origins[i] = replace(origin, related_sha256=(*origin.related_sha256, source, raw))
        image = dict(code="Recording", session_id=copy.session_id, source=source, raw=raw,
                     copy=copy.original_sha256, bgr=copy.pixels_sha256, group=origin.group,
                     pts=i * 1500, timebase=[1, 90000], w=copy.width, h=copy.height,
                     partition="train", extra="original orientation")
        objects = [
            dict(id=j, status=("accepted", "corrected")[j], category="bottle", box=box,
                 reason="visible", note="private object note")
            for j, box in enumerate(d.boxes)
        ]
        objects.extend([
            dict(id=10, status="manual", category="other", box=[1, 1, 6, 8], reason="", note=""),
            dict(id=11, status="doubt" if d.status == G else "rejected", category="bottle",
                 box=[6, 1, 8, 8], reason="reflection", note=""),
        ])
        row = dict(objects=objects, decision={P: "Exhaustiva", N: "Sin botellas", G: "Parcial"}[d.status],
                   swept=d.status != G, done=True, lighting="luz fría", occlusion="parcial",
                   truncated=True, note="private row note")
        items.append(dict(image=image, row=row, history=["proposal", "edit"]))
    scope = replace(scope, origins=tuple(origins))
    review = _encode(dict(schema="sanvic-autolabel-review-v1", batch="generated", assisted=True,
                          partition="train", adjudication=None, items=items, model=_pin("model")))
    return review, _bind(scope, review), data


def _export(review, scope, data, **changes):
    pin = scope.commitment()
    kw = dict(resolve=lambda: scope, recipient="operator", current=lambda key: key == pin,
              clock=lambda: 12)
    return export_reference(review, *data, **(kw | changes))


def _grant(scope, export):
    return ConversionScope(scope.commitment(), _sha(export.reference), _sha(export.sidecar), 11, 19)


def _convert(review, scope, data, export, grant, **changes):
    keys = {scope.commitment(), grant.commitment()}
    kw = dict(export=export, recipient="operator", resolve=lambda: scope,
              resolve_conversion=lambda: grant, current=lambda key: key in keys, clock=lambda: 12)
    return convert(review, *data, **(kw | changes))


def _check_formats(scope, result):
    # COCO 2017 instances: sparse IDs among the original 90 taxonomy slots.
    ids = sorted(set(range(1, 91)) - {12, 26, 29, 30, 45, 66, 68, 69, 71, 83})
    categories = dict(zip(COCO_LABELS, ids, strict=True))
    assert COCO_LABELS[39] == "bottle" and categories["bottle"] == 44
    coco = json.loads(result.coco)
    assert coco["categories"] == [{"id": categories["bottle"], "name": "bottle"}]
    expected = [(i, d) for i, d in enumerate(scope.decisions) if d.status != G]
    assert len(coco["images"]) == len(result.yolo) == len(expected)
    assert [a["id"] for a in coco["annotations"]] == list(range(1, 1 + sum(
        len(d.boxes) for _, d in expected
    )))
    for (i, d), image, (name, body) in zip(expected, coco["images"], result.yolo, strict=True):
        w, h = d.copy.width, d.copy.height
        assert image == dict(id=i+1, width=w, height=h, file_name=f"images/frame_{i:012d}.png")
        assert name == f"labels/frame_{i:012d}.txt"
        assert (body == b"") == (d.status == N)
        annotations = [a for a in coco["annotations"] if a["image_id"] == image["id"]]
        for box, ann, line in zip(d.boxes, annotations, body.decode().splitlines(), strict=True):
            assert ann["category_id"] == 44 and ann["iscrowd"] == 0
            x, y, width, height = ann["bbox"]
            assert all(type(v) is int for v in ann["bbox"])
            assert (x, y, x + width, y + height) == box and ann["area"] == width * height
            label, *values = line.split()
            assert label == "0"
            cx, cy, dx, dy = map(Fraction, values)
            # Recover doubled centers and lengths independently of float edge decoding.
            actual = (2*w*cx, 2*h*cy, w*dx, h*dy)
            l, t, r, b = box
            assert all(abs(n - p) < Fraction(1, 10**10)
                       for n, p in zip(actual, (l+r, t+b, r-l, b-t), strict=True))


@pytest.mark.parametrize("states", list(product((P, N, G), repeat=3)))
def test_native_cvat_and_two_formats_for_every_coverage_pattern(states):
    review, scope, data = _fixture(states)
    export = _export(review, scope, data)
    assert export.reference == _build(scope, data)
    rows = list(FrameReader(BytesIO(export.reference), "reference"))
    assert rows == (_cvat(states, data) if any(s != G for s in states) else [])
    result = _convert(review, scope, data, export, _grant(scope, export))
    _check_formats(scope, result)


def test_exact_assisted_history_inventory_exposure_and_output_commitments():
    review, scope, data = _fixture()
    items = json.loads(review)["items"]
    pins = tuple(_pin(["sanvic-autolabel-review-row-v1", _sha(review), i]) for i in range(3))
    assert review_commitments(review) == pins
    export = _export(review, scope, data)
    grant = _grant(scope, export)
    assert grant.commitment() == _pin(["sanvic-autolabel-coco-yolo-v1", asdict(grant)])
    result = _convert(review, scope, data, export, grant)
    for sidecar in (export.sidecar, result.sidecar):
        index = json.loads(sidecar)
        assert index["assisted"] is True and index["partition"] == "train"
        assert index["review_sha256"] == _sha(review)
        assert index["reference_sha256"] == _sha(export.reference)
        assert index["reference_scope"] == scope.commitment()
        assert [index[f"{k}_sha256"] for k in ("manifest", "media_index", "provenance", "schedule")] == [
            _sha(blob) for blob in data
        ]
        for i, (entry, d, item) in enumerate(zip(index["items"], scope.decisions, items, strict=True)):
            assert entry["position"] == i and entry["session_id"] == d.copy.session_id
            assert entry["review_sha256"] == pins[i] and entry["ruling_sha256"] == d.ruling_sha256
            assert entry["status"] == d.status and entry["exposed"] is True
            assert entry["exposure_sha256"] == d.copy.exposure_sha256
            for key in ("lighting", "occlusion", "truncated"):
                assert entry[key] == item["row"][key]
            for key in ("source", "pts", "timebase", "raw", "copy", "bgr", "group"):
                assert entry["image"][key] == item["image"][key]
    assert index["bottle"] == {"sanvic": 39, "coco": 44, "yolo": 0}
    assert index["conversion_scope"] == grant.commitment()
    assert index["reference_sidecar_sha256"] == _sha(export.sidecar)
    assert index["coco_sha256"] == _sha(result.coco)
    assert index["yolo_sha256"] == {k: _sha(v) for k, v in result.yolo}
    assert b"private" not in export.sidecar + result.sidecar + result.coco
    for changed in (review + b" ", review.replace(b"proposal", b"edited"),
                    review.replace(b"row note", b"new note"), review.replace(b"90000", b"50000")):
        with pytest.raises(ValueError, match="Unbound"):
            _export(changed, scope, data)


@pytest.mark.parametrize("change", [
    dict(assisted=1), dict(assisted=False), dict(partition="test"), dict(adjudication="approved"),
    dict(batch=""), dict(schema="v2"), dict(items=[]),
])
def test_only_the_assisted_train_envelope_is_eligible_for_commitments(change):
    review, _, _ = _fixture()
    with pytest.raises(ValueError):
        review_commitments(_encode(json.loads(review) | change))


def test_no_ambiguous_envelopes_or_mutable_input():
    review, _, _ = _fixture()
    for changed in (b"\xff", bytearray(review), review + review, review.replace(b"null", b"NaN"),
                    b'{"batch":"same",' + review[1:], review.replace(b'"adjudication": null, ', b""),
                    b'{"score":1e500,' + review[1:], b" " * (16 * 1024**2 + 1)):
        with pytest.raises(ValueError):
            review_commitments(changed)


@pytest.mark.parametrize("changes", [
    dict(partition="validation"), dict(session_id="wrong"), dict(group="wrong"), dict(w=21.0),
    dict(h=12), dict(source=_pin("wrong")), dict(raw=_pin("wrong")),
    dict(copy=_pin("wrong")), dict(bgr=_pin("wrong")), dict(pts=1500),
    dict(pts=False), dict(pts=1500.0), dict(timebase=[2, 180000]),
])
def test_even_new_row_seals_cannot_override_the_source_or_position(changes):
    review, scope, data = _fixture()
    doc = json.loads(review)
    doc["items"][0]["image"].update(changes)
    changed = _encode(doc)
    with pytest.raises(ValueError):
        _export(changed, _bind(scope, changed), data)


def test_still_with_no_pts_and_rejected_gap_keep_original_positions():
    review, scope, data = _fixture((G, N))
    doc = json.loads(review)
    for item in doc["items"]:
        image = item["image"]
        image.update(source=image["raw"], pts=None, timebase=None)
    doc["items"][0]["row"]["decision"] = "Rechazada"
    review = _encode(doc)
    scope = _bind(scope, review)
    export = _export(review, scope, data)
    _check_formats(scope, _convert(review, scope, data, export, _grant(scope, export)))
    a, b = scope.decisions
    swapped = (replace(a, review_sha256=b.review_sha256), replace(b, review_sha256=a.review_sha256))
    with pytest.raises(ValueError, match="Unbound"):
        _export(review, replace(scope, decisions=swapped), data)


@pytest.mark.parametrize("index,field,value", [
    (0, "decision", "Parcial"), (0, "decision", "Rechazada"), (0, "swept", False),
    (1, "decision", "Exhaustiva"), (1, "swept", False), (2, "done", False),
    (0, "objects", []), (1, "decision", "Parcial"),
])
def test_no_partial_or_inferred_coverage(index, field, value):
    review, scope, data = _fixture()
    doc = json.loads(review)
    doc["items"][index]["row"][field] = value
    changed = _encode(doc)
    with pytest.raises(ValueError):
        _export(changed, _bind(scope, changed), data)


@pytest.mark.parametrize("index,changes", [
    (0, dict(category="other")), (0, dict(status="rejected")), (0, dict(category="cup")),
    (0, dict(box=[0, 0, True, 13])), (0, dict(box=[0, 0, 2, 13])), (0, dict(box=[0, 0, 22, 13])),
    (1, dict(category="bottle")), (1, dict(status="ignored")), (1, dict(status="pending")),
    (1, dict(status="doubt")), (1, dict(status="unknown")),
])
def test_no_reclassification_or_unresolved_objects(index, changes):
    review, scope, data = _fixture()
    doc = json.loads(review)
    doc["items"][index]["row"]["objects"][0].update(changes)
    changed = _encode(doc)
    with pytest.raises(ValueError):
        _export(changed, _bind(scope, changed), data)


def test_external_hold_can_only_narrow_and_canonical_withdrawals_still_block():
    review, scope, data = _fixture()
    first, *rest = scope.decisions
    gap = replace(first, status=G, boxes=(), ruling_sha256=_pin("hold"))
    held = replace(scope, decisions=(gap, *rest))
    export = _export(review, held, data)
    result = _convert(review, held, data, export, _grant(held, export))
    assert result.yolo == (("labels/frame_000000000001.txt", b""),)
    with pytest.raises(PermissionError, match="Withheld"):
        _export(review, replace(held, withheld_keys=frozenset({"related"})), data)
    for exposed in (False, None):
        origin = replace(scope.origins[0], exposed=exposed)
        with pytest.raises(ValueError):
            _export(review, replace(scope, origins=(origin, *scope.origins[1:])), data)
    with pytest.raises(ValueError):
        _export(review, replace(scope, decisions=(replace(first, boxes=first.boxes[::-1]), *rest)), data)


def test_permissions_before_processing_and_active_at_every_boundary(monkeypatch):
    review, scope, data = _fixture()
    export = _export(review, scope, data)
    grant = _grant(scope, export)
    args = review, scope, data, export, grant
    trace = []
    _convert(*args, current=lambda pin: trace.append(pin) is None)
    assert trace == [scope.commitment(), grant.commitment()] * (len(trace) // 2)
    assert len(trace) >= 12
    for i in range(len(trace)):
        active = iter([True] * i + [False])
        with pytest.raises(PermissionError):
            _convert(*args, current=lambda key: next(active))
    for i in range(len(trace) // 2):
        ticks = iter([13] * i + [12 if i else 10])
        with pytest.raises(PermissionError):
            _convert(*args, clock=lambda: next(ticks))
    monkeypatch.setattr(conversion, "_read", lambda *a: pytest.fail("No access before authorization"))
    for changes in (dict(resolve=lambda: None), dict(recipient="else"), dict(current=lambda key: 1),
                    dict(clock=lambda: 20), dict(clock=lambda: 12.0)):
        with pytest.raises(PermissionError):
            _export(review, scope, data, **changes)
        with pytest.raises(PermissionError):
            _convert(*args, **changes)
    for changes in (dict(resolve_conversion=lambda: None), dict(clock=lambda: 19),
                    dict(current=lambda key: key == scope.commitment()),
                    dict(resolve_conversion=lambda: replace(grant, reference_scope=_pin("wrong")))):
        with pytest.raises(PermissionError):
            _convert(*args, **changes)


def test_no_conversion_from_substituted_inputs_even_with_resealed_output(monkeypatch):
    review, scope, data = _fixture()
    export = _export(review, scope, data)
    grant = _grant(scope, export)
    for changes in (dict(valid_from=True), dict(valid_until=11), dict(reference_scope=""),
                    dict(reference_sha256=None), dict(sidecar_sha256="bad")):
        with pytest.raises(ValueError):
            replace(grant, **changes)
    monkeypatch.setattr(conversion, "_formats", lambda *a: pytest.fail("Premature conversion"))
    for altered in (replace(export, sidecar=export.sidecar + b"\n"),
                    replace(export, reference=export.reference.replace(b'"class_id":39', b'"class_id":44'))):
        with pytest.raises(ValueError):
            _convert(review, scope, data, altered, _grant(scope, altered))
    for field in ("reference_sha256", "sidecar_sha256"):
        with pytest.raises(ValueError):
            _convert(review, scope, data, export, replace(grant, **{field: _pin("wrong")}))
    for i in range(4):
        changed = list(data)
        changed[i] += b" "
        with pytest.raises(ValueError):
            _convert(review, scope, changed, export, grant)


def test_runtime_roundtrip_rejects_class_swaps_and_native_loss(monkeypatch):
    review, scope, data = _fixture()
    export = _export(review, scope, data)
    args = review, scope, data, export, _grant(scope, export)
    result = _convert(*args)
    coco, yolo = result.coco, result.yolo
    (name, text), other = yolo
    for pair in (
        (coco.replace(b'"category_id":44', b'"category_id":39'), yolo),
        (coco, ((name, b"39" + text[1:]), other)),
        (coco, ((name, text.replace(text.split()[1], b"0.9", 1)), other)),
        (coco, yolo[::-1]), (coco, yolo[:-1]),
    ):
        monkeypatch.setattr(conversion, "_formats", lambda *a: pair)
        with pytest.raises(ValueError):
            _convert(*args)


def test_single_pixel_and_full_edges_at_box_budget_with_odd_dimensions():
    review, scope, data = _fixture((P,))
    w, h = 8191, 2399
    boxes = ((0, 0, w, h),) + tuple((w-i, h-1, w-i+1, h) for i in range(1, 500))
    doc = json.loads(review)
    doc["items"][0]["image"].update(w=w, h=h)
    doc["items"][0]["row"]["objects"] = [
        dict(id=i, status="manual", category="bottle", box=b, reason="", note="")
        for i, b in enumerate(boxes)
    ]
    review = _encode(doc)
    prov = list(map(json.loads, data[2].splitlines()))
    prov[1].update(source_size=[w, h], png_size=[w, h])
    data = (*data[:2], _lines(prov), _lines([json.loads(data[3]) | dict(width=w, height=h)]))
    d, = scope.decisions
    d = replace(d, copy=replace(d.copy, width=w, height=h), boxes=boxes)
    scope = _bind(replace(scope, decisions=(d,), provenance_sha256=_sha(data[2]),
                          schedule_sha256=_sha(data[3])), review)
    export = _export(review, scope, data)
    _check_formats(scope, _convert(review, scope, data, export, _grant(scope, export)))
