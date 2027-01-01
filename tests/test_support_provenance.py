from dataclasses import fields, replace

import pytest

from tools.support_provenance import Run, inventory_seal, model_card, preflight


def plan():
    resources = {"item": {"bytes": 1, "sha256": "b"*64}}
    data = {field.name: "a"*64 for field in fields(Run)}
    data.update(resources=inventory_seal(resources), commit="c"*40, partition="dev")
    return Run(**data), resources


def test_custody_is_not_integral_or_permission():
    run, resources = plan()
    options = dict(approved_seal=run.seal, version="sanvic-custodia-v4/1", status=0,
                   resources=resources, segments={"s": {"descriptor": True, "integral": False}},
                   required_segments=frozenset({"s"}), flags={}, attestations={})
    errors = preflight(run, run, **options)
    assert {"segment_integral", "evaluacion_autorizada", "independent_review"} <= set(errors)
    options["segments"]["s"]["integral"] = True
    options["flags"] = dict(modelo_congelado_existente=True, manifiesto_verificado=True,
                            compatibilidad_estructural=True, elegibilidad_evaluacion=True,
                            evaluacion_autorizada=True, evaluacion_completada=False)
    options["attestations"] = dict(isolated=True, rights=True, source_verified=True,
                                   clock_verified=True, reference_sealed=True, independent_review=True,
                                   protocol_frozen=True, compatible_profile=True, permission_current=True)
    assert not preflight(run, run, **options)
    resources["item"]["bytes"] = 2
    options.update(status=2)
    options["flags"]["evaluacion_autorizada"] = 1
    drift = replace(run, recipe="f"*64)
    assert set(preflight(run, drift, **options)) == {
        "recipe", "incomplete_inventory", "inventory_changed", "evaluacion_autorizada"}
    with pytest.raises(ValueError):
        replace(run, partition="test")


def test_card_cannot_attach_other_results_or_invent_support():
    run, _ = plan()
    item = dict(run=run.seal, authorized=True, result="b"*64, counts={"precision": [0, 0]})

    def card(**change):
        return model_card(run, approved_seal=run.seal, metadata={}, evaluations=(dict(item, **change),))

    draft = card()
    assert draft["draft"] and "license" in draft["missing"]
    assert not draft["evaluations"][0]["counts"]["precision"]["defined"]
    for changed in (dict(run=replace(run, candidate="e"*64).seal), dict(counts={"missing": [1]}),
                    dict(counts={"precision": [1, 0]}), dict(authorized=1)):
        with pytest.raises(ValueError):
            card(**changed)


def temporal_fixture():
    from dataclasses import asdict
    from test_offline_multi_crossing_evaluation import plan as agenda, rows
    from sanvic.offline_multi_crossing_evaluation import MultiCrossingTrial
    from tools.mvp16 import fingerprint

    first = agenda()
    second = replace(first, initial=replace(first.initial, session_id="other"),
                     windows=tuple(replace(w, session="other") for w in first.windows))
    trials = (MultiCrossingTrial(first, rows()), MultiCrossingTrial(second, ()))
    run = replace(plan()[0], groups=fingerprint([["lab", "family"], ["other", "family"]]),
                  reference=fingerprint([fingerprint(asdict(first)), fingerprint(asdict(second))]))
    pin = fingerprint([run.seal, 0, [fingerprint([fingerprint(asdict(r)) for r in rows()]),
                                     fingerprint([])]])
    return dict(run=run, approved_seal=run.seal, trials=trials, tolerance_ns=0,
                metadata={"name": "generated"}, approved_input=pin, permitted=lambda *_: True)


def test_temporal_card_includes_empty_session_and_binds_the_full_report():
    from dataclasses import asdict
    from sanvic.offline_multi_crossing_evaluation import evaluate_multi_crossing_sessions
    from tools.mvp16 import fingerprint
    from tools.support_provenance import temporal_model_card

    opts = temporal_fixture()
    card = temporal_model_card(**opts)
    result, = card["evaluations"]
    assert card["draft"] and "license" in card["missing"]
    expected = evaluate_multi_crossing_sessions(opts["trials"], tolerance_ns=0)
    assert result["result"] == fingerprint([opts["approved_input"], asdict(expected)])
    counts = result["counts"]
    assert counts["recall"] == counts["precision_known"] == dict(numerator=1, denominator=2, defined=True)
    assert counts["mean_delay_upper_ns_on_hits"] == dict(numerator=3, denominator=1, defined=True)
    assert counts["false_alarms_per_negative_window"] == counts["missed_positive_windows"]
    assert counts["mandatory_violations_per_slot"] == dict(numerator=1, denominator=24, defined=True)
    assert counts["missing_frames"] == dict(numerator=4, denominator=8, defined=True)
    assert counts["supported_slots"] == dict(numerator=12, denominator=24, defined=True)
    assert counts["evaluable_object_ns"] == dict(numerator=62, denominator=300, defined=True)


def test_temporal_card_rejects_rebinding_and_withdrawal():
    from tools.support_provenance import temporal_model_card

    opts = temporal_fixture()
    run = opts["run"]
    a, b = opts["trials"]
    for field in ("commit", "resources", "environment", "candidate", "profile", "reference",
                  "groups", "protocol", "evaluator", "partition"):
        value = "validation" if field == "partition" else "e"*len(getattr(run, field))
        changed = replace(run, **{field: value})
        with pytest.raises(ValueError):
            temporal_model_card(**(opts | dict(run=changed, approved_seal=changed.seal)))
    for change in (dict(trials=(a,)), dict(trials=(b, a)), dict(tolerance_ns=1),
                   dict(trials=(replace(a, predictions=a.predictions[:-1]), b)),
                   dict(trials=(replace(a, predictions=iter(a.predictions)), b))):
        with pytest.raises(ValueError):
            temporal_model_card(**(opts | change))
    for stage in range(3):
        calls = iter([True]*stage + [1])
        with pytest.raises(PermissionError):
            temporal_model_card(**(opts | dict(permitted=lambda *_: next(calls))))


def test_temporal_card_without_predictions_keeps_undefined_ratios():
    from tools.mvp16 import fingerprint
    from tools.support_provenance import temporal_model_card

    opts = temporal_fixture()
    opts["trials"] = tuple(replace(t, predictions=()) for t in opts["trials"])
    opts["approved_input"] = fingerprint([opts["approved_seal"], 0, [fingerprint([])]*2])
    counts = temporal_model_card(**opts)["evaluations"][0]["counts"]
    assert counts["missing_frames"] == dict(numerator=8, denominator=8, defined=True)
    assert counts["recall"] == dict(numerator=0, denominator=2, defined=True)
    for key in ("precision_known", "mean_delay_upper_ns_on_hits"):
        assert counts[key] == dict(numerator=0, denominator=0, defined=False)
