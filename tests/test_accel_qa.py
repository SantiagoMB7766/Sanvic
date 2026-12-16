from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

import pytest

from tools.accel_qa import predeclare, reconcile


CLASSES = tuple(f"object {i}" for i in range(14))


def _lot():
    rows, decisions = [], {}
    for i in range(40):
        task, digest = f"Y16-{i:03}", f"{i:064x}"
        rows.append(dict(tarea=task, sha256_copia=digest, sha256_original=f"{100+i:064x}",
                         pixeles_sha256=f"{200+i:064x}", ancho=20, alto=12, grupo_origen=f"g{i}",
                         particion="validation15" if 34 <= i < 38 else "train15"))
        decisions[task] = dict(datos=dict(digest=digest, decision="aprobada" if i < 38 else "rechazada",
                                          duda="no", Miguel=True, Santiago=True, almacenamiento=True,
                                          anotacion=True, inspeccion=True, preparacion=True, entrega=True,
                                          inspeccionada=True, atribucion=True))
    return rows, decisions


def _plan(rows, decisions):
    return predeclare(rows, decisions, CLASSES, current=lambda *_: True)


def test_control_is_pinned_before_labels_and_independent_of_inventory_order():
    rows, decisions = _lot()
    plan = _plan(rows, decisions)
    assert _plan(rows[::-1], decisions) == plan
    expected = sorted(range(34), key=lambda i: sha256(b"Y16-QA-r1:%064x" % i).hexdigest())[:7]
    assert plan.control == tuple(f"Y16-{i:03}" for i in [34, 35, 36, 37, *expected])
    assert len(plan.copies) == 38
    with pytest.raises(PermissionError):
        predeclare(rows, decisions, CLASSES, current=lambda task, _: task != "Y16-002")


@pytest.mark.parametrize("field", ["grupo_origen", "sha256_original", "pixeles_sha256", "sha256_copia", "tarea"])
def test_cross_split_aliases_are_rejected(field):
    rows, decisions = _lot()
    rows[34][field] = rows[1][field]
    with pytest.raises(ValueError):
        _plan(rows, decisions)


def _submission(role):
    plan = _plan(*_lot())
    primary = {item.task: dict(task=item.task, reviewer=role, digest=item.digest, classes=list(CLASSES),
                               boxes=[[CLASSES[0], 0, 0, 20, 12]], decision="Exhaustiva", note="")
               for item in plan.copies}
    control = {k: dict(deepcopy(primary[k]), reviewer="B" if role == "A" else "A") for k in plan.control}
    return dict(plan=plan, primary=primary, control=control, expected_plan=plan, role=role, independent=True)


@pytest.mark.parametrize("role", ["A", "B"])
def test_review_differences_and_partial_sheets_do_not_count_as_support(role):
    args = _submission(role)
    a, b, c, d = args["plan"].control[:4]
    args["control"][a]["boxes"][0][-1] = 11
    args["primary"][b].update(decision="Parcial", boxes=[])
    for review in (args["control"], args["primary"]):
        review[c].update(note="uncertain")
        review[d].update(decision="Sin objetos de las 14 clases", boxes=[])
    result = reconcile(**args)
    assert result["pending"][a] == {"differences": ["boxes"], "doubt": False}
    assert result["pending"][b]["doubt"] and result["pending"][c]["doubt"]
    assert result["groups"] == {("validation15", "negative"): 1, ("train15", CLASSES[0]): 34}
    with pytest.raises(PermissionError):
        reconcile(**(args | {"independent": False}))
    with pytest.raises(ValueError):
        reconcile(**(args | {"expected_plan": replace(args["plan"], seal="wrong")}))
    del args["control"][a]
    with pytest.raises(ValueError):
        reconcile(**args)


@pytest.mark.parametrize("box", [[CLASSES[0], 0, 0, 0, 1], [CLASSES[0], 0, 0, 21, 12],
                                 [CLASSES[0], False, 0, 1, 1], ["Ignorar", 0, 0, 1, 1],
                                 [CLASSES[0], 0, 0, 20, 12], [CLASSES[0], 0, 0, 1]])
def test_incomplete_invalid_and_duplicate_boxes_fail(box):
    args = _submission("A")
    args["primary"]["Y16-000"]["boxes"].append(box)
    with pytest.raises(ValueError, match="box"):
        reconcile(**args)
