"""Custodian-side checks for the proposed Y16 session. Does not issue or unlock a package."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import re

from tools.accel_qa import Plan
from tools.mvp16 import fingerprint


def _selection(config: dict) -> str:
    # Exact UTF-8 serializer of the offline editor (including non-ASCII names).
    ordered = sorted(config["items"], key=lambda item: item["id"])
    data = ["Y16", config["classes"], ordered]
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _items(config: dict, role: str, classes: tuple[str, ...]) -> dict[str, tuple[str, int, int]]:
    if (set(config) != set("batch classes expires items kind role version".split())
            or config["kind"] != "Y16" or config["role"] != role
            or type(config["version"]) is not int or config["version"] != 1
            or type(config["expires"]) is not int or config["expires"] <= 0
            or config["classes"] != list(classes) or not re.fullmatch("[0-9a-f]{20}", config["batch"])):
        raise ValueError("Unexpected session scope")
    items = {}
    for item in config["items"]:
        key = item["id"]
        if (set(item) != {"id", "digest", "w", "h"} or not re.fullmatch("Y16-[0-9]{3}", key)
                or key in items or not all(type(item[k]) is int for k in ("w", "h"))):
            raise ValueError("Invalid blind copy")
        items[key] = (item["digest"], item["w"], item["h"])
    return items


def bind_aliases(plan: Plan, original_b: dict) -> Plan:
    """Translate by copy digest, never by position, task number or acquisition order."""
    items = _items(original_b, "B", plan.classes)
    aliases = {d: key for key, (d, _, _) in items.items()}
    if (len(items) != len(aliases) or len(items) != 38 or len(plan.copies) != len(items)
            or set(items.values()) != {(c.digest, c.width, c.height) for c in plan.copies}):
        raise ValueError("Changed copies or geometry")
    lookup = {c.task: aliases[c.digest] for c in plan.copies}
    return Plan(tuple(replace(c, task=lookup[c.task]) for c in plan.copies), plan.classes,
                tuple(lookup[k] for k in plan.control), fingerprint([plan.seal, _selection(original_b)]))


@dataclass(frozen=True)
class Edition:
    config: dict
    issued: int


def check_editions(plan: Plan, original_b: dict, primary_b: Edition, control_a: Edition, *,
                   current: Callable[[str, str], bool], permission_end: int | None) -> str:
    """Validate proposed scopes against the earlier B, not an authorization to renew.

    The caller checks the independently authenticated issuance records and
    supplies the earliest nonzero permission deadline across all copies.
    """
    blind = bind_aliases(plan, original_b)
    full = _items(original_b, "B", plan.classes)
    sample = {k: full[k] for k in blind.control}
    if len(sample) != 11 or primary_b.config["batch"] == original_b["batch"]:
        raise ValueError("Unexpected renewal or control")
    for edition, role, expected, limit in ((primary_b, "B", full, 48*3600), (control_a, "A", sample, 3600)):
        if _items(edition.config, role, plan.classes) != expected:
            raise ValueError("Blind assignment changed")
        expires = edition.config["expires"]
        if (type(edition.issued) is not int or edition.issued <= 0 or not 0 < expires-edition.issued <= limit
                or (permission_end is not None and (type(permission_end) is not int or expires > permission_end))
                or any(current(role, digest) is not True for digest, _, _ in expected.values())):
            raise PermissionError("Invalid term or missing current permission")
    return fingerprint(["Y16-SESSION-r1", blind.seal, primary_b.issued, primary_b.config,
                        control_a.issued, control_a.config])


def check_commitments(plan: Plan, original_b: dict, primary_b: Edition, control_a: Edition,
                      primary: dict, control: dict, *, expected: str, now: int,
                      current: Callable[[str, str], bool], permission_end: int | None) -> str:
    """Bind the two original commitments to their *different* frozen selections.

    Only the custodian sees both. No closure data, fabricated peer, export
    token or editor configuration is produced here.
    """
    verified_editions = check_editions(plan, original_b, primary_b, control_a,
                                       current=current, permission_end=permission_end)
    if (type(now) is not int or not re.fullmatch("[0-9a-f]{64}", expected)
            or expected != verified_editions or primary["sha256_cierre"] == control["sha256_cierre"]):
        raise ValueError("Changed editions or duplicate submission")
    for edition, receipt, role in ((primary_b, primary, "B"), (control_a, control, "A")):
        cfg = edition.config
        if (set(receipt) != set("lote rol seleccion sha256_cierre cerrado".split())
                or receipt["lote"] != cfg["batch"] or receipt["rol"] != role or cfg["role"] != role
                or receipt["seleccion"] != _selection(cfg) or type(receipt["cerrado"]) is not int
                or not edition.issued <= receipt["cerrado"] < cfg["expires"] or receipt["cerrado"] > now
                or not re.fullmatch("[0-9a-f]{64}", receipt["sha256_cierre"])):
            raise ValueError("Unbound or late commitment")
    return fingerprint([expected, primary, control])
