"""Use only fabricated files and an external in-memory authorization oracle."""
from dataclasses import asdict, replace
from hashlib import sha256
import json

import pytest

import test_bottle_production as examples
from sanvic import detection, nanodet
from tools import bottle_scope as gate
from tools.corpus_binding import CopyEvidence
from tools.corpus_lineage import Origin


generated_request = examples.request_data


def _scope(request):
    rows = examples._lines(request.corpus.manifest)[1:-1]
    sources = examples._lines(request.corpus.provenance)[1:-1]
    native = examples._lines(request.schedule)
    copies, history = [], []
    for row, source, image in zip(rows, sources, native, strict=True):
        copies.append(CopyEvidence(row["session_id"], "v2", source["source_sha256"],
                                   image["width"], image["height"], image["pixels"],
                                   "1"*64, "2"*64, "3"*64, "4"*64))
        history.append(Origin(row["session_id"], row["group_id"], row["video_sha256"],
                              True, True, (source["source_sha256"],)))
    history.append(Origin("separate", "other", "0"*64, None))
    model = detection if request.role == "baseline" else nanodet
    return gate.InferenceScope(request, "lab", "dev_bottle_inference", model.MODEL_SHA256,
                               100, 200, tuple(copies), tuple(history), frozenset({"0"*64}))


def _hash(value):
    return sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def _pin(scope):
    r = scope.request
    request = dict(corpus=dict(partition=r.corpus.partition, manifest=str(r.corpus.manifest),
                               media_index=str(r.corpus.media_index), annotations=str(r.corpus.annotations),
                               provenance=str(r.corpus.provenance)),
                   plan=str(r.plan), plan_sha256=r.plan_sha256, schedule=str(r.schedule),
                   weights=str(r.weights), media_root=str(r.media_root),
                   destination=str(r.destination), role=r.role)
    return _hash(["dev-bottle-inference-v1", request, scope.recipient, scope.purpose, scope.model_sha256,
                  scope.valid_from, scope.valid_until, [_hash(asdict(c)) for c in scope.copies],
                  [_hash(asdict(o)) for o in scope.origins], sorted(scope.withheld_sha256)])


def _run(scope, **changes):
    pin = _pin(scope)
    kwargs = dict(request=scope.request, recipient="lab", resolve=lambda: scope,
                  current=lambda value: value == pin, clock=lambda: 100)
    return gate.produce_authorized(**(kwargs | changes))


@pytest.mark.parametrize("role", ["baseline", "candidate"])
def test_authorized_production(generated_request, role, monkeypatch):
    r = replace(generated_request, role=role)
    scope = _scope(r)
    calls = examples._model(monkeypatch, r)
    assert scope.commitment() == _pin(scope)
    result = _run(scope, clock=lambda: 199)
    assert result.report["frames_exported"] == 3
    assert result.delivery.receipts.read_bytes() == r.schedule.read_bytes()
    assert calls == ["load", (8, 12, 3), (9, 13, 3), (10, 14, 3)]


@pytest.mark.parametrize("invalid", [
    dict(recipient="   "), dict(recipient="x\n"), dict(purpose="dev_reference_audit"),
    dict(purpose="annotation"), dict(purpose="train"), dict(purpose="evaluation"),
    dict(valid_from=True), dict(valid_from=-1), dict(valid_until=100),
    dict(valid_until=2**63), dict(valid_until=125.), dict(model_sha256=nanodet.MODEL_SHA256),
    dict(copies=()), dict(copies=(None,)), dict(origins=()), dict(origins=(None,)),
    dict(withheld_sha256={"0"*64}), dict(withheld_sha256=frozenset({"0"})),
])
def test_invalid_scope(generated_request, invalid):
    with pytest.raises(ValueError):
        replace(_scope(generated_request), **invalid)


@pytest.mark.parametrize("field", [
    "recipient", "clock", "role", "plan", "plan_sha256", "schedule", "weights", "destination",
    "media_root", "annotations", "manifest", "media_index", "provenance", "partition",
])
def test_wrong_operation_rejected_before_io(generated_request, field):
    r = generated_request
    scope = _scope(r)
    changes = {}
    if field == "recipient":
        changes["recipient"] = "else"
    elif field == "clock":
        changes["clock"] = lambda: 200
    elif field in ("role", "plan_sha256"):
        changes["request"] = replace(r, **{field: "candidate" if field == "role" else "0"*64})
    elif hasattr(r.corpus, field):
        value = "train" if field == "partition" else r.plan.parent/"unbound"
        changes["request"] = replace(r, corpus=replace(r.corpus, **{field: value}))
    else:
        changes["request"] = replace(r, **{field: r.plan.parent/"other"})
    r.plan.unlink()
    with pytest.raises(PermissionError):
        _run(scope, **changes)
    examples._clean(r)


@pytest.mark.parametrize("field", [
    "version", "geometry_sha256", "permission_sha256", "recipe_sha256", "exposure_sha256",
    "history", "exposure", "withdrawal", "validity",
])
def test_resealed_candidate_cannot_replace_external_pin(generated_request, field):
    original = _scope(generated_request)
    if field == "history":
        changed = replace(original, origins=original.origins[:-1])
    elif field == "exposure":
        changed = replace(original, origins=(*original.origins[:-1],
                                           replace(original.origins[-1], exposed=False)))
    elif field == "withdrawal":
        changed = replace(original, withheld_sha256=frozenset())
    elif field == "validity":
        changed = replace(original, valid_until=300)
    else:
        copy = replace(original.copies[0], **{field: "v3" if field == "version" else "f"*64})
        changed = replace(original, copies=(copy, *original.copies[1:]))
    generated_request.plan.unlink()
    with pytest.raises(PermissionError, match="Inactive"):
        _run(original, resolve=lambda: changed)


@pytest.mark.parametrize("fault", [
    "direct", "via_original", "transitive", "missing", "extra", "reordered",
    "original", "pixel", "session", "width", "height", "unanchored", "same_scene", "signal",
])
def test_inconsistent_grant_blocks_before_reference_or_media(generated_request, monkeypatch, fault):
    r = generated_request
    scope = _scope(r)
    a, b, c, other = scope.origins
    x, y, z = scope.copies
    if fault == "direct":
        scope = replace(scope, withheld_sha256=frozenset({a.sha256}))
    elif fault == "via_original":
        scope = replace(scope, withheld_sha256=frozenset({x.original_sha256}))
    elif fault == "unanchored":
        scope = replace(scope, withheld_sha256=frozenset({"d"*64}))
    elif fault == "transitive":
        bridge = Origin("old", "one", "9"*64, False, related_sha256=(other.sha256,))
        scope = replace(scope, origins=(*scope.origins, bridge))
    elif fault == "same_scene":
        scope = replace(scope, origins=(replace(a, scene="desk"), b, c, replace(other, scene="desk")))
    elif fault == "signal":
        scope = replace(scope, origins=(replace(a, possible_groups=("unknown",)), b, c, other))
    elif fault == "missing":
        scope = replace(scope, copies=(x, y))
    elif fault == "extra":
        scope = replace(scope, copies=(x, y, z, z))
    elif fault == "reordered":
        scope = replace(scope, copies=(y, x, z))
    else:
        fields = {"pixel": ("pixels_sha256", "7"*64), "original": ("original_sha256", "8"*64),
                  "session": ("session_id", "x"), "width": ("width", 21), "height": ("height", 33)}
        field, value = fields[fault]
        scope = replace(scope, copies=(replace(x, **{field: value}), y, z))
    r.corpus.annotations.unlink()
    calls = examples._model(monkeypatch, r)
    with pytest.raises((PermissionError, ValueError)):
        _run(scope)
    assert not calls
    examples._clean(r)


@pytest.mark.parametrize("invalid", [False, None, 1, "true", {}])
def test_withdrawn_during_forward(generated_request, monkeypatch, invalid):
    scope = _scope(generated_request)
    calls = examples._model(monkeypatch, generated_request)
    with pytest.raises(PermissionError, match="Inactive"):
        _run(scope, current=lambda pin: invalid if len(calls) >= 2 else True)
    assert calls == ["load", (8, 12, 3)]
    examples._clean(generated_request)


@pytest.mark.parametrize("late", [99, 100, 200, 201, True, 101.])
def test_clock_is_monotone_across_preflight_and_forward(generated_request, monkeypatch, late):
    scope = _scope(generated_request)
    calls = examples._model(monkeypatch, generated_request)
    with pytest.raises(PermissionError, match="time"):
        _run(scope, clock=lambda: late if calls else 101)
    assert calls == ["load"]
    examples._clean(generated_request)


@pytest.mark.parametrize("target", ["manifest", "provenance", "schedule", "media_index"])
def test_preflight_has_an_aggregate_metadata_cap(generated_request, target, monkeypatch):
    r = generated_request
    scope = _scope(r)
    path = r.schedule if target == "schedule" else getattr(r.corpus, target)
    path.write_bytes(b" "*4097)
    monkeypatch.setattr(gate, "_METADATA_LIMIT", 4096)
    with pytest.raises(ValueError, match="Oversized"):
        _run(scope)
    examples._clean(r)


@pytest.mark.parametrize("target", ["manifest", "provenance", "schedule", "plan", "media_index"])
def test_changed_documents_stop_before_reading_annotations(generated_request, target):
    r = generated_request
    scope = _scope(r)
    path = getattr(r, target) if hasattr(r, target) else getattr(r.corpus, target)
    rows = examples._lines(path)
    if target == "manifest":
        rows[1]["group_id"] = "else"
    elif target == "provenance":
        rows[1]["source_sha256"] = "c"*64
    elif target == "schedule":
        rows[0]["conditions"] = ["new"]
    elif target == "media_index":
        rows[1]["relative_path"] = "else.png"
    else:
        rows[0]["frames"] += 1
    path.write_bytes(b"".join(examples._bytes(row) + b"\n" for row in rows))
    r.corpus.annotations.unlink()
    with pytest.raises((ValueError, PermissionError)):
        _run(scope)
    examples._clean(r)


@pytest.mark.parametrize("fault", ["wrong_model", "class", "missing_reference", "other_role",
                                    "wrong_budget", "incomplete", "identity", "scope"])
def test_inconsistent_pinned_plan_never_opens_reference(generated_request, fault):
    r = generated_request
    plan, = examples._lines(r.plan)
    if fault == "wrong_model":
        plan["models"]["baseline"]["detector"]["model_sha256"] = nanodet.MODEL_SHA256
    elif fault == "class":
        plan["class_id"] = 39.0
    elif fault == "missing_reference":
        del plan["metadata"]["reference_sha256"]
    elif fault == "other_role":
        del plan["models"]["candidate"]
    elif fault == "wrong_budget":
        plan["metadata"]["max_forwards"] = 1
    elif fault == "incomplete":
        del plan["revision"]
    elif fault == "identity":
        plan["metadata"]["media_index_sha256"] = "5"*64
    else:
        plan["scope"] = "other"
    r.plan.write_bytes(examples._bytes(plan) + b"\n")
    scope = _scope(replace(r, plan_sha256=examples._digest(r.plan)))
    r.corpus.annotations.unlink()
    with pytest.raises(ValueError):
        _run(scope)
    examples._clean(r)


def test_reject_reference_audit_snapshot(generated_request):
    from tools.corpus_authority import DevAuthority

    r = generated_request
    scope = _scope(r)
    audit = DevAuthority("1"*64, "lab", "dev_reference_audit", 100, 200,
                         examples._digest(r.corpus.manifest), examples._digest(r.corpus.annotations),
                         (39,), scope.origins, frozenset(o.sha256 for o in scope.origins if o.selected),
                         scope.withheld_sha256)
    r.plan.unlink()
    with pytest.raises(PermissionError, match="Unbound"):
        _run(scope, resolve=lambda: audit, current=lambda _: True)
    examples._clean(r)
