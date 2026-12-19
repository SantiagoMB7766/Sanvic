"""Custody-only adapter for the existing single-review DEV export, not an evaluation grant."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import re
from zipfile import ZipFile

from sanvic.offline_action_evaluation import ReferenceAction
from sanvic.offline_action_segments import OriginalTimeline, SegmentMap, audit_action_segments
from sanvic.temporal import Interval
from tools.action_dino_lab import _ns, _unique
from tools.mvp16 import canonical


@dataclass(frozen=True)
class Frozen:
    source: OriginalTimeline
    maps: tuple[SegmentMap, ...]
    reference: tuple[ReferenceAction, ...]
    seal: str


def _read(data: bytes) -> dict:
    value = json.loads(data, object_pairs_hook=_unique)
    if type(value) is not dict:
        raise ValueError("Expected object")
    return value


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def _closure(data: bytes, manifest: dict, commitment: dict) -> list[dict]:
    with ZipFile(BytesIO(data)) as archive:
        if (sorted(archive.namelist()) != ["recibo.json", "revision.jsonl"]
                or any(member.file_size > 1_048_576 for member in archive.infolist())):
            raise ValueError("Unexpected closure contents")
        raw = archive.read("revision.jsonl")
        receipt = _read(archive.read("recibo.json"))
    if (not _digest(data) == manifest["sha256_cierre"] == commitment["sha256_cierre"]
            or not _digest(raw) == manifest["sha256_jsonl"] == receipt["sha256"]
            or not manifest["lote"] == receipt["batch"] == commitment["lote"]
            or not receipt["role"] == commitment["rol"] == "A"
            or receipt["human_declaration"] is not True or receipt["config"] != manifest["config"]
            or type(receipt["closed"]) is not int or type(commitment["cerrado"]) is not int
            or receipt["closed"] != commitment["cerrado"]):
        raise ValueError("Incompatible commitment or receipt")
    return [_read(line) for line in raw.splitlines()]


def load_frozen(files: dict[str, bytes], *, expected: str, custody: bool) -> Frozen:
    """Read only the four sealed payloads and SHA256.txt, supplied in memory.

    The trusted custodian checks the independent outer seal, current permission
    and declarations. Never search a directory or extract files to disk.
    """
    if custody is not True:
        raise PermissionError("Current DEV custody required")
    names = {"referencia.json", "cobertura.jsonl", "cerrado.zip", "compromiso.json"}
    if (set(files) != names | {"SHA256.txt"} or any(type(b) is not bytes or len(b) > 2**20
                                                  for b in files.values())
            or _digest(files["SHA256.txt"]) != expected):
        raise ValueError("Unexpected export or seal")
    hashes = [line.split() for line in files["SHA256.txt"].decode("ascii").splitlines()]
    if sorted(hashes) != sorted([_digest(files[k]), k] for k in names):
        raise ValueError("Changed payload")
    doc = _read(files["referencia.json"])
    if (doc["schema"] != "dev-unica-r1" or not doc["acuerdo"].startswith("DEC-M-DEV-REVIEW-ONE r1 ")
            or doc["evaluacion_autorizada"] is not False or doc["independiente_verificada"] is not False
            or doc["sha256_compromiso"] != _digest(files["compromiso.json"])
            or len(doc["segmentos"]) != 10):
        raise ValueError("Unexpected single-review reference")
    reviews = _closure(files["cerrado.zip"], doc, _read(files["compromiso.json"]))
    cells = iter(files["cobertura.jsonl"].splitlines())
    timeline: list[int] = []
    maps = []
    reviewed = []
    reference = []
    totals: Counter[str] = Counter()
    previous_end = None
    for number, (part, row) in enumerate(zip(doc["segmentos"], reviews, strict=True), 1):
        pts = tuple(map(_ns, part["pts_ns"]))
        end = _ns(part["end_ns"])
        if (not 2 <= len(pts) <= 256 or part["first"] != len(timeline) or end <= pts[-1]
                or (previous_end is not None and pts[0] != previous_end)
                or row["reviewer"] != "A" or row["boundaries"] != []
                or (part["id"], part["digest"], part["clock"]) != (row["task"], row["digest"], row["clock"])
                or not re.fullmatch("[0-9a-f]{64}", part["map_sha256"])):
            raise ValueError("Unsupported segment, reader break or identity")
        maps.append(SegmentMap(part["id"], doc["original"], part["digest"], doc["session"],
                               doc["grupo"], "dev", part["first"], pts, tuple(t-pts[0] for t in pts)))
        # Preserve human marks, including separate adjacent actions. Do not
        # infer continuity at a seam, invent a tail or turn uncertainty into idle.
        index = 0
        schedule = []
        for mark, (a, b, label, flag, start, stop) in enumerate(row["marks"]):
            if (type(a) is not int or type(b) is not int or not index == a < b < len(pts)
                    or (start, stop) != (str(pts[a]), str(pts[b]))
                    or label not in ("lift", "place", "idle", "reach", "slide", "ambiguous",
                                     "occlusion", "absent", "error")
                    or flag not in ("", "incompleta", "sin visibilidad", "no evaluable", "duda")
                    or (flag == "incompleta" and label not in ("lift", "place"))
                    or (flag in ("sin visibilidad", "no evaluable", "duda")
                        and label in ("lift", "place", "idle", "reach", "slide"))):
                raise ValueError("Unbound or incomplete review")
            index = b
            kind = "censura"
            if not flag and label in ("lift", "place", "idle", "reach", "slide"):
                span = Interval(pts[a], pts[b])
                reviewed.append(span)
                kind = "negativo"
                if label in ("lift", "place"):
                    reference.append(ReferenceAction(("lift", "place").index(label), span))
                    kind = "accion"
            schedule.extend([(kind, mark)] * (b-a))
        if index != len(pts)-1:
            raise ValueError("Missing interior coverage")
        schedule.append(("costura" if number < 10 else "cola", None))
        for t, u, (kind, mark) in zip(pts, (*pts[1:], end), schedule, strict=True):
            expected_cell = dict(index=len(timeline), segmento=number, inicio_ns=str(t),
                                 fin_ns=str(u), tipo=kind, marca=mark)
            cell = next(cells, None)
            if cell is None or canonical(_read(cell)) != canonical(expected_cell):
                raise ValueError("Coverage and closure disagree")
            totals[kind] += u-t
            timeline.append(t)
        previous_end = end
    if (len(timeline) != 2416 or next(cells, None) is not None
            or canonical(totals) != canonical(doc["ns"])):
        raise ValueError("Unbalanced DEV export")
    source = OriginalTimeline(doc["original"], doc["session"], doc["grupo"], "dev",
                              tuple(timeline), end, tuple(reviewed))
    audit_action_segments((source,), maps)
    return Frozen(source, tuple(maps), tuple(reference), expected)
