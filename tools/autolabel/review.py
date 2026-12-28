"""Editable copies of proposals, append-only revisions and sealed assisted review."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import math
import os
from pathlib import Path
import re
import time

from .campaign import (
    Campaign, Gate, MAX_EXPORT, check_items, check_prediction, digest, encode, publish, read_file,
    read_record, record,
)
from .proposals import recipe


POSITIVE = {"accepted", "corrected", "manual"}
UNKNOWN = {"pending", "doubt", "ignored"}
FIELDS = {"objects", "decision", "lighting", "occlusion", "truncated", "note", "done", "swept"}
OBJECT_FIELDS = {"id", "box", "status", "reason", "category", "note"}


class InvalidReview(ValueError):
    """Short error safe to show in the private editor."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise InvalidReview(message)


def text(value: object, size: int = 250) -> bool:
    return (type(value) is str and len(value) <= size
            and all(c.isprintable() or c == "\n" for c in value))


def initial(predictions: list[dict]) -> dict:
    """Deliberately has no user, metadata, or previous review input."""
    return {
        "objects": [{"id": p["id"], "box": p["box"].copy(), "category": "bottle",
                     "status": "pending", "reason": "", "note": ""} for p in predictions],
        "decision": "", "occlusion": "", "truncated": "", "lighting": "",
        "note": "", "done": False, "swept": False,
    }


def validate(row: dict, predictions: list[dict], image: dict) -> None:
    require(type(row) is dict and set(row) == FIELDS, "Ficha incompatible.")
    require(type(row["done"]) is bool and type(row["swept"]) is bool
            and text(row["note"]) and type(row["objects"]) is list
            and len(row["objects"]) <= 1500, "Revisa la nota o la cantidad de regiones.")
    choices = {
        "decision": ("Exhaustiva", "Sin botellas", "Parcial", "Rechazada"),
        "occlusion": ("No", "Sí", "Incierta"), "truncated": ("No", "Sí", "Incierto"),
        "lighting": ("Uniforme", "Sombras", "Reflejos", "Baja", "Mixta", "Incierta"),
    }
    for key, allowed in choices.items():
        require(row[key] in allowed or (not row["done"] and row[key] == ""),
                "Completa alcance, oclusión, truncamiento e iluminación.")
    original = {p["id"]: p["box"] for p in predictions}
    seen: set[str] = set()
    positives = []
    unresolved = False
    for obj in row["objects"]:
        require(type(obj) is dict and set(obj) == OBJECT_FIELDS, "Objeto incompatible.")
        name, box, state = obj["id"], obj["box"], obj["status"]
        require(text(name, 80) and name not in seen and text(obj["reason"]) and text(obj["note"]),
                "Identificador repetido o nota incompatible.")
        seen.add(name)
        require(type(box) is list and len(box) == 4 and all(type(k) is int for k in box)
                and 0 <= box[0] < box[2] <= image["w"] and 0 <= box[1] < box[3] <= image["h"],
                "La caja debe quedar dentro de la foto, con anchura y altura positivas.")
        require(type(state) is str and state in POSITIVE | UNKNOWN | {"rejected"}
                and (obj["category"] == "bottle"
                     or (obj["category"] == "other" and state == "rejected")),
                "Solo las botellas pueden aceptarse.")
        if name in original:
            require(state != "manual", "Las propuestas conservan su origen.")
            if state == "accepted":
                require(box == original[name], "La geometría modificada requiere corrección.")
            if state == "corrected":
                require(box != original[name], "Acepta la propuesta si coincide con la original.")
        else:
            require(bool(re.fullmatch(r"m-[a-zA-Z0-9-]{1,72}", name))
                    and state in {"manual", "ignored", "doubt", "rejected"},
                    "La caja añadida debe identificarse como manual.")
        if state == "rejected":
            require(bool(obj["reason"].strip()), "Indica el motivo de descarte.")
        if state in ("doubt", "ignored") and row["done"]:
            require(bool(obj["reason"].strip() or obj["note"].strip()), "Explica la duda o exclusión.")
        if state in POSITIVE:
            positives.append(tuple(box))
        unresolved |= state in UNKNOWN
    require(original.keys() <= seen, "Conserva las propuestas descartadas en el historial.")
    if not row["done"]:
        return
    require(len(positives) <= 500 and len(positives) == len(set(positives)),
            "Revisa cajas idénticas o el límite de 500 botellas.")
    if row["decision"] in ("Exhaustiva", "Sin botellas"):
        require(row["swept"] and not unresolved, "Revisa toda la foto y resuelve las zonas pendientes.")
        require(bool(positives) == (row["decision"] == "Exhaustiva"),
                "El alcance debe coincidir con las botellas anotadas.")
    else:
        require(bool(row["note"].strip()), "Explica el alcance parcial o el rechazo de la imagen.")


def counts(row: dict) -> dict:
    states = Counter(o["status"] for o in row["objects"])
    return {"accepted": states["accepted"], "corrected": states["corrected"],
            "rejected": states["rejected"], "manual": states["manual"],
            "remaining": states["pending"] + states["doubt"] + states["ignored"],
            "ignored": states["ignored"], "doubts": states["doubt"]}


def check_delivery(doc: dict, gate: Gate) -> None:
    """Recheck editor commitments independently of the files and the operator's seal."""
    gate()
    plan = doc["plan"]
    expected = recipe()
    # Conversion may run under a different installation. Preserve the recorded
    # versions while requiring the same weights and processing contract.
    for package in ("opencv", "numpy"):
        version = plan["recipe"][package]
        if not text(version, 80) or not version.strip():
            raise ValueError("Invalid generator environment")
        expected[package] = version
    if (doc["schema"] != "sanvic-autolabel-review-v1" or doc["assisted"] is not True
            or doc["partition"] != "train" or doc["adjudication"] is not None
            or type(doc["items"]) is not list or digest(plan) != doc["campaign"]
            or doc["batch"] != plan["batch"] or plan["partition"] != "train"
            or plan["assisted"] is not True or encode(plan["recipe"]) != encode(expected)
            or type(plan["version"]) is not int or plan["version"] != 1
            or not re.fullmatch("[0-9a-f]{64}", plan["scope"])):
        raise ValueError("Wrong assisted review")
    check_items(plan["items"])
    for i, (entry, image) in enumerate(zip(doc["items"], plan["items"], strict=True)):
        gate()
        machine, row = entry["prediction"], entry["row"]
        if (encode(entry["image"]) != encode(dict(image, session_id=f"frame-{i:04d}"))
                or not row["done"] or type(entry["rev"]) is not int or entry["rev"] < 1
                or type(entry["active_ms"]) is not int or not 0 <= entry["active_ms"] <= 3600000*entry["rev"]
                or not re.fullmatch("[0-9a-f]{64}", entry["parent"])
                or digest(machine) != entry["machine"]):
            raise ValueError("Incomplete or unbound review")
        check_prediction(doc["campaign"], i, machine, image)
        validate(row, machine["predictions"], image)
    gate()


class ReviewBook:
    """Single-writer owner. Each save is bound to the exact machine record."""

    def __init__(self, campaign: Campaign) -> None:
        self.c = campaign
        self.c.check()
        self._states: dict[int, dict] = {}
        self._summary: dict[int, tuple[int, float]] = {}
        self._lengths: dict[int, int] = {}
        self._last = 0
        self._last_time = 0
        self.delivery = campaign.path / "review.json"
        self.seal = campaign.path / "review.sha256"
        self._header_bytes = len(encode(self._envelope([]))) + campaign.size - 1
        files = self._journal()
        for i in range(self.c.size):
            self._recover(i, files.get(i, []))
        if os.path.lexists(self.seal) or os.path.lexists(self.delivery):
            self._finish_seal()
        self.c.check()

    def _journal(self) -> dict[int, list[Path]]:
        # One directory walk for the entire lot, even for long edit histories.
        index: dict[int, list[Path]] = {}
        for path in self.c.path.iterdir():
            if not path.name.startswith(("review-", "ack-")):
                continue
            match = re.fullmatch(r"(?:review|ack)-([0-9]{4})-[0-9]{8}\.(?:json|sha256)", path.name)
            if not match or int(match[1]) >= self.c.size:
                raise ValueError("Unbound journal entry")
            index.setdefault(int(match[1]), []).append(path)
        return index

    def _recover(self, i: int, files: list[Path] | None = None) -> None:
        machine = self.c.prediction(i)
        if files is None:
            files = self._journal().get(i, [])
        history = sorted(p for p in files if p.name.startswith("review-"))
        acknowledgements = sorted(p for p in files if p.name.startswith("ack-"))
        if (len(acknowledgements) > len(history) or len(acknowledgements) < len(history)-1
                or any(p != self._ack(i, r) for r, p in enumerate(acknowledgements, 1))):
            raise ValueError("Missing or orphaned revision")
        if machine is None:
            if history or i in self._states:
                raise ValueError("Orphaned review history")
            return
        predictions = machine["predictions"]
        parent = binding = digest(machine)
        row = initial(predictions)
        validate(row, predictions, self.c.item(i))
        active = 0
        for rev, path in enumerate(history, 1):
            self.c.access()
            entry = read_record(path)
            if (path != self._path(i, rev) or type(entry["rev"]) is not int or entry["rev"] != rev
                    or type(entry["index"]) is not int or entry["index"] != i
                    or type(entry["active_ms"]) is not int or not 0 <= entry["active_ms"] <= 3_600_000
                    or type(entry["utc"]) not in (int, float) or not math.isfinite(entry["utc"])
                    or not text(entry["action"], 80) or not entry["action"].strip()
                    or entry["parent"] != parent or entry["machine"] != binding
                    or entry["campaign"] != self.c.pin):
                raise ValueError("Broken revision chain")
            row = entry["row"]
            validate(row, predictions, self.c.item(i))
            active += entry["active_ms"]
            parent = digest(entry)
            if rev <= len(acknowledgements) and read_file(self._ack(i, rev)) != parent.encode():
                raise ValueError("Revision receipt mismatch")
            if entry["utc"] > self._last_time:
                self._last, self._last_time = i, entry["utc"]
        candidate = dict(rev=len(history), parent=parent, machine=binding,
                         row=row, active_ms=active)
        if i in self._states and encode(candidate) != encode(self._states[i]):
            raise ValueError("History changed on disk")
        # A crash can leave only the final immutable row awaiting confirmation.
        if len(acknowledgements) < len(history):
            publish(self._ack(i, len(history)), parent.encode(), self.c.check)
        self._states[i] = candidate
        self._summary[i] = len(predictions), machine["ms"]
        self._lengths[i] = len(encode(self._entry(i, machine, candidate)))

    def _entry(self, i: int, machine: dict, state: dict) -> dict:
        return {"image": dict(self.c.item(i), session_id=f"frame-{i:04d}"),
                "prediction": machine, **state}

    def _projected(self) -> int:
        """Exact canonical size for known rows. Unprocessed photos are excluded."""
        return self._header_bytes + sum(self._lengths.values())

    def _path(self, i: int, rev: int):
        return self.c.path / f"review-{i:04}-{rev:08}.json"

    def _ack(self, i: int, rev: int):
        return self.c.path / f"ack-{i:04}-{rev:08}.sha256"

    def _state(self, i: int) -> tuple[dict, dict]:
        machine = self.c.prediction(i)
        require(machine is not None, "Aún no se ha procesado esta foto.")
        if i not in self._states:
            self._recover(i)
        s = self._states[i]
        if digest(machine) != s["machine"]:
            raise ValueError("Changed prediction")
        if s["rev"] and (digest(read_record(self._path(i, s["rev"]))) != s["parent"]
                         or read_file(self._ack(i, s["rev"])) != s["parent"].encode()):
            raise ValueError("Changed review")
        return s, machine

    def status(self, expires: int) -> dict:
        self.c.check()
        items = []
        for i, image in enumerate(self.c.items):
            item = {k: image[k] for k in ("w", "h", "code", "pts")}
            if i not in self._states and os.path.lexists(self.c.path / f"machine-{i:04}.json"):
                self._recover(i)
            if i in self._states:
                # Polling only needs summaries. Load/save/export recheck the
                # underlying immutable records before returning any annotations.
                state = "ready"
                s = self._states[i]
                row = s["row"]
                item.update(counts(row), count=self._summary[i][0], ms=self._summary[i][1],
                            active_ms=s["active_ms"],
                            rev=s["rev"], decision=row["decision"], done=row["done"])
            else:
                state = self.c.status(i)
                item.update(counts(initial([])), count=0, ms=0, rev=0, decision="", done=False)
            items.append(dict(item, state=state))
        self.c.check()
        return {"batch": self.c.batch, "expires": expires, "items": items,
                "closed": os.path.lexists(self.seal), "last": self._last,
                "export_bytes": self._projected(), "export_limit": MAX_EXPORT}

    def load(self, i: int) -> dict:
        self.c.check()
        s, machine = self._state(i)
        self.c.check()
        return {"rev": s["rev"], "predictions": machine["predictions"], "row": deepcopy(s["row"])}

    def _open(self) -> None:
        self.c.check()
        require(not os.path.lexists(self.delivery) and not os.path.lexists(self.seal),
                "La entrega ya está cerrada.")

    def save(self, i: int, rev: int, row: dict, action: str, active_ms: int) -> dict:
        self._open()
        s, machine = self._state(i)
        require(type(rev) is int and 0 <= rev < 99_999_999, "Revisión incompatible.")
        require(text(action, 80) and bool(action.strip()) and type(active_ms) is int
                and 0 <= active_ms <= 3_600_000, "Acción incompatible.")
        validate(row, machine["predictions"], self.c.item(i))
        if rev + 1 == s["rev"]:
            previous = read_record(self._path(i, s["rev"]))
            if (previous["action"] == action and previous["active_ms"] == active_ms
                    and encode(previous["row"]) == encode(row)):
                return {"rev": s["rev"]}
        require(s["rev"] == rev, "Existe otra revisión guardada. No se ha sobrescrito.")
        entry = dict(row=deepcopy(row), index=i, rev=rev+1, action=action, active_ms=active_ms,
                     utc=time.time(), machine=s["machine"], parent=s["parent"], campaign=self.c.pin)
        candidate = dict(s, rev=rev+1, row=entry["row"], active_ms=s["active_ms"]+active_ms)
        length = len(encode(self._entry(i, machine, candidate)))
        # Preserve drafts. Prevent the operator from confirming a batch that
        # cannot fit the converter, with the current set of prepared images.
        require(not row["done"] or self._projected()-self._lengths[i]+length <= MAX_EXPORT,
                "La entrega supera 16 MiB. Conserva el borrador y solicita dividir el lote.")
        path, receipt = self._path(i, rev+1), self._ack(i, rev+1)
        try:
            record(path, entry, self._open)
        except FileExistsError:
            # Lost response or interrupted read-back. Accept only the same save.
            previous = read_record(path)
            if encode(previous) != encode(dict(entry, utc=previous["utc"])):
                raise
            entry = previous
        self._open()
        if not os.path.lexists(receipt):
            publish(receipt, digest(entry).encode(), self._open)
        if read_file(receipt) != digest(entry).encode():
            raise ValueError("Invalid acknowledgement")
        self._open()
        s.update(candidate, parent=digest(entry))
        self._lengths[i] = length
        self._last = i
        return {"rev": rev+1}

    def hold(self, i: int) -> None:
        self._open()
        image = self.c.item(i)
        # Once the marker exists the host must deny even read-back.
        def before() -> None:
            if not os.path.lexists(self.c.path / "retencion.json"):
                self._open()
        record(self.c.path / "retencion.json", dict(index=i, code=image["code"], pts=image["pts"],
                                                   campaign=self.c.pin, utc=time.time()), before)
        self.c.cancel.set()

    def _document(self) -> dict:
        self.c.check()
        files = self._journal()
        items = []
        for i in range(self.c.size):
            self.c.access()
            self._recover(i, files.get(i, []))
            s, machine = self._state(i)
            require(s["rev"] > 0 and s["row"]["done"], "Falta confirmar alguna fotografía.")
            items.append(self._entry(i, machine, s))
            require(self._projected() <= MAX_EXPORT, "La entrega supera el límite de 16 MiB.")
        self.c.check()
        return self._envelope(items)

    def _envelope(self, items: list[dict]) -> dict:
        return {
            "schema": "sanvic-autolabel-review-v1", "assisted": True, "partition": "train",
            "campaign": self.c.pin, "batch": self.c.batch, "adjudication": None,
            "plan": read_record(self.c.path / "campaign.json"), "items": items,
        }

    def _finish_seal(self) -> None:
        data = read_file(self.delivery, MAX_EXPORT)
        if data != encode(self._document()):
            raise ValueError("Delivery and history differ")
        expected = (sha256(data).hexdigest()+"\n").encode()
        if not os.path.lexists(self.seal):
            publish(self.seal, expected, self.c.check)
        if read_file(self.seal) != expected:
            raise ValueError("Invalid delivery seal")
        self.c.check()

    def export(self) -> None:
        self._open()
        data = encode(self._document())
        publish(self.delivery, data, self.c.check, MAX_EXPORT)
        self._finish_seal()
