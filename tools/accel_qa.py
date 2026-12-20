"""Custodian-only Y16 QA r2. No media, review UI, adjudication or export."""

from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
import re
from typing import Callable

from tools.mvp16 import fingerprint
from tools.mvp16_blind import discrepancies


@dataclass(frozen=True)
class Copy:
    task: str
    digest: str
    original: str
    pixels: str
    group: str
    split: str
    width: int
    height: int


@dataclass(frozen=True)
class Plan:
    copies: tuple[Copy, ...]
    classes: tuple[str, ...]
    control: tuple[str, ...]
    seal: str


def predeclare(inventory: list[dict], decisions: dict, classes: tuple[str, ...],
               *, current: Callable[[str, str], bool]) -> Plan:
    """Pin the complete directed lot before reading either submission.

    The custodian verifies the source seals, provenance and current scope.
    No excluded copy is returned. Distinct group names do not prove independence.
    """
    if (len(inventory) != 40 or len(decisions) != 40 or type(classes) is not tuple
            or len(classes) != 14 or len(set(classes)) != 14 or {"Ignorar", "negative"}.intersection(classes)
            or not all(type(c) is str and c.strip() for c in classes)):
        raise ValueError("Unexpected Y16 inventory or vocabulary")
    seen: set[str] = set()
    groups: dict[str, str] = {}
    copies = []
    for row in inventory:
        task, digest = row["tarea"], row["sha256_copia"]
        if not re.fullmatch("Y16-[0-9]{3}", task) or task in seen or task not in decisions:
            raise ValueError("Duplicate or unknown task")
        seen.add(task)
        permission = decisions[task]["datos"]
        if permission["digest"] != digest:
            raise ValueError("Decision for another copy")
        if permission["decision"] == "rechazada":
            continue
        if (permission["decision"] != "aprobada" or permission["duda"] != "no"
                or not all(permission[k] is True for k in (
                    "Miguel", "Santiago", "almacenamiento", "anotacion", "inspeccionada", "atribucion",
                    "inspeccion", "preparacion", "entrega"))
                or current(task, digest) is not True):
            raise PermissionError("Missing or stale Y16 authorization")
        item = Copy(task, digest, row["sha256_original"], row["pixeles_sha256"],
                    row["grupo_origen"], row["particion"], row["ancho"], row["alto"])
        if (not all(re.fullmatch("[0-9a-f]{64}", d) for d in (digest, item.original, item.pixels))
                or not all(type(n) is int and n > 0 for n in (item.width, item.height))
                or type(item.group) is not str or not item.group.strip()
                or groups.setdefault(item.group, item.split) != item.split):
            raise ValueError("Invalid copy or cross-partition group")
        copies.append(item)
    if (Counter(c.split for c in copies) != {"train15": 34, "validation15": 4}
            or any(len({getattr(c, field) for c in copies}) != len(copies)
                   for field in ("digest", "original", "pixels"))):
        raise ValueError("Incomplete, duplicated or changed directed lot")
    copies.sort(key=lambda c: c.task)
    train = sorted((c for c in copies if c.split == "train15"),
                   key=lambda c: sha256(("Y16-QA-r1:" + c.digest).encode("ascii")).digest())
    control = tuple(c.task for c in copies if c.split == "validation15") + tuple(
        c.task for c in train[:(len(train)+4)//5])
    seal = fingerprint(["Y16-QA-r2", [asdict(c) for c in copies], classes, control, fingerprint(decisions)])
    return Plan(tuple(copies), classes, control, seal)


def _check(row: dict, item: Copy, role: str, classes: tuple[str, ...]) -> bool:
    """Check the existing editor's final rows. True means unresolved."""
    state, boxes, note = row["decision"], row["boxes"], row["note"]
    if (set(row) != set("task digest reviewer classes boxes decision note".split())
            or (row["task"], row["digest"], row["reviewer"], row["classes"]) != (
                item.task, item.digest, role, list(classes))
            or type(note) is not str or len(note) > 250 or not note.isprintable()
            or type(boxes) is not list or len(boxes) > 2000
            or state not in ("Exhaustiva", "Sin objetos de las 14 clases", "Parcial", "Rechazada")
            or (state == "Exhaustiva" and not boxes)
            or (state == "Sin objetos de las 14 clases" and boxes)):
        raise ValueError("Incompatible or unfinished sheet")
    seen = set()
    for box in boxes:
        if type(box) is not list or len(box) != 5:
            raise ValueError("Incomplete box")
        label, x, y, right, bottom = box
        if (label not in (*classes, "Ignorar") or (label == "Ignorar" and state == "Exhaustiva")
                or any(type(n) is not int for n in box[1:])
                or not 0 <= x < right <= item.width or not 0 <= y < bottom <= item.height
                or tuple(box) in seen):
            raise ValueError("Invalid or repeated box")
        seen.add(tuple(box))
    return bool(note) or state in ("Parcial", "Rechazada")


def reconcile(plan: Plan, primary: dict[str, dict], control: dict[str, dict], *,
              role: str, expected_plan: Plan, independent: bool) -> dict:
    """Compare already verified closures, never generate a reference or a verdict.

    expected_plan is freshly reconstructed from authenticated inputs under
    current permissions; plan is the independently frozen predeclaration.
    """
    if independent is not True or role not in ("A", "B"):
        raise PermissionError("Independent authorized review required")
    if (plan != expected_plan or set(primary) != {c.task for c in plan.copies}
            or set(control) != set(plan.control)):
        raise ValueError("Plan or review coverage changed")
    other = "B" if role == "A" else "A"
    pending = {}
    support: dict[tuple[str, str], set[str]] = {}
    for item in plan.copies:
        key = item.task
        a = primary[key]
        doubt = _check(a, item, role, plan.classes)
        changed = []
        if key in control:
            b = control[key]
            doubt |= _check(b, item, other, plan.classes)
            changed = discrepancies(a, b) if role == "A" else discrepancies(b, a)
        if doubt or changed:
            pending[key] = {"doubt": doubt, "differences": changed}
            continue
        for label in {box[0] for box in a["boxes"]} or {"negative"}:
            support.setdefault((item.split, label), set()).add(item.group)
    return {"pending": pending, "groups": {k: len(v) for k, v in support.items()}}
