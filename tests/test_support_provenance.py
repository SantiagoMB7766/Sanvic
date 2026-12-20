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
