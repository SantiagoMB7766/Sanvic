from copy import deepcopy
from hashlib import sha256
import json

import pytest

from test_accel_qa import _lot, _plan
from tools.accel_session import Edition, bind_aliases, check_commitments, check_editions


def _scope():
    plan = _plan(*_lot())
    items = [dict(id=f"Y16-{900-i}", digest=c.digest, w=c.width, h=c.height)
             for i, c in enumerate(plan.copies)]
    original = dict(kind="Y16", version=1, batch="a"*20, expires=10,
                    classes=list(plan.classes), role="B", items=items)
    blind = bind_aliases(plan, original)
    primary = Edition(dict(original, batch="b"*20, expires=20+48*3600, items=deepcopy(items[::-1])), 20)
    sample = [deepcopy(i) for i in items if i["id"] in blind.control]
    control = Edition(dict(original, batch="c"*20, role="A", expires=3620, items=sample), 20)
    return dict(plan=plan, original_b=original, primary_b=primary, control_a=control,
                permission_end=None, current=lambda *_: True)


def _commitment(edition):
    c = edition.config
    data = [c["kind"], c["classes"], sorted(c["items"], key=lambda j: j["id"])]
    digest = sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(lote=c["batch"], rol=c["role"], cerrado=25, seleccion=digest,
                sha256_cierre=c["role"].lower()*64)


def test_native_commitments_have_distinct_predeclared_scopes():
    args = _scope()
    seal = check_editions(**args)
    primary = _commitment(args["primary_b"])
    control = _commitment(args["control_a"])
    assert primary["seleccion"] != control["seleccion"]
    assert len(check_commitments(**args, expected=seal, now=26, primary=primary, control=control)) == 64
    for changed in (dict(seleccion=primary["seleccion"]), dict(sha256_cierre=primary["sha256_cierre"]),
                    dict(cerrado=19), dict(cerrado=3620), dict(rol="B")):
        with pytest.raises(ValueError):
            check_commitments(**args, expected=seal, now=4000, primary=primary, control=control | changed)
    args["primary_b"].config["expires"] -= 1
    with pytest.raises(ValueError):
        check_commitments(**args, expected=seal, now=26, primary=primary, control=control)


@pytest.mark.parametrize("change", ["deadline", "revoked", "past", "alias", "geometry", "extra", "old"])
def test_reissue_cannot_widen_selection_or_term(change):
    args = _scope()
    cfg = args["primary_b"].config
    if change == "deadline":
        cfg["expires"] += 1
    elif change == "revoked":
        args["current"] = lambda role, _: role != "A"
    elif change == "past":
        args["permission_end"] = 30
    elif change == "alias":
        cfg["items"][0]["id"] = "Y16-001"
    elif change == "geometry":
        cfg["items"][0]["w"] += 1
    elif change == "extra":
        args["control_a"].config["items"] = cfg["items"]
    else:
        cfg["batch"] = args["original_b"]["batch"]
    with pytest.raises((ValueError, PermissionError)):
        check_editions(**args)
