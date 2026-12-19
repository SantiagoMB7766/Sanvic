from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from tools.accel_reference import load_frozen


def _export(change=""):
    def encode(data):
        return json.dumps(data).encode()

    def digest(data):
        return sha256(data).hexdigest()

    doc = dict(schema="dev-unica-r1", acuerdo="DEC-M-DEV-REVIEW-ONE r1 #280/7741619684",
               evaluacion_autorizada=False, independiente_verificada=False, config="v1", lote="batch",
               original="e"*64, grupo="g", session="s", segmentos=[], ns=Counter())
    reviews, cells = [], []
    for k in range(10):
        n = 256 if k < 9 else 112
        start = len(cells)
        pts = [str(10*i+1) for i in range(start, start+n+1)]
        part = dict(id=f"c{k}", digest=str(k)*64, map_sha256="b"*64, clock="clock",
                    first=start, pts_ns=pts[:-1], end_ns=pts[-1])
        doc["segmentos"].append(part)
        marks = [[0, 1, "lift", "incompleta", pts[0], pts[1]],
                 [1, 2, "place", "", pts[1], pts[2]], [2, n-1, "slide", "", pts[2], pts[-2]]]
        reviews.append(dict(reviewer="A", boundaries=[], task=part["id"], digest=part["digest"],
                            clock=part["clock"], marks=marks))
        for i in range(n):
            kind = ("censura" if i == 0 else "accion" if i == 1 else "negativo" if i < n-1
                    else "costura" if k != 9 else "cola")
            doc["ns"][kind] += 10
            cells.append(dict(index=start+i, segmento=k+1, inicio_ns=pts[i], fin_ns=pts[i+1],
                              tipo=kind, marca=min(i, 2) if i < n-1 else None))
    if change == "censor":
        cells[0]["tipo"] = "negativo"
    if change == "overlap":
        reviews[1]["marks"][1][0] = 0
    if change == "seam":
        cells[255]["marca"] = 2
    if change == "tail":
        cells.pop()
    if change == "identity":
        reviews[-1]["task"] = "c0"
    raw = b"\n".join(map(encode, reviews))
    receipt = dict(config="v1", role="A", batch="batch", closed=7, human_declaration=True,
                   sha256=digest(raw) if change != "receipt" else "0"*64)
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("revision.jsonl", raw)
        z.writestr("recibo.json", encode(receipt))
    commitment = encode(dict(rol="A", lote="batch", cerrado=7, sha256_cierre=digest(buf.getvalue())))
    doc.update(sha256_compromiso=digest(commitment), sha256_cierre=digest(buf.getvalue()),
               sha256_jsonl=digest(raw))
    files = {"compromiso.json": commitment, "cerrado.zip": buf.getvalue(), "referencia.json": encode(doc),
             "cobertura.jsonl": b"\n".join(map(encode, cells))}
    files["SHA256.txt"] = "\n".join(f"{digest(v)}  {k}" for k, v in files.items()).encode()
    return dict(files=files, expected=digest(files["SHA256.txt"]), custody=True)


def test_frozen_interiors_exclude_incomplete_actions_seams_and_tail():
    args = _export()
    frozen = load_frozen(**args)
    assert len(frozen.reference) == 10 and {a.label for a in frozen.reference} == {1}
    assert sum(i.duration_ns for i in frozen.source.reviewed) == 23960
    assert frozen.source.duration_ns == 24161
    assert frozen.maps[-1].first_index == 2304
    with pytest.raises(PermissionError):
        load_frozen(**(args | {"custody": False}))
    args["files"]["referencia.json"] += b" "
    with pytest.raises(ValueError, match="payload"):
        load_frozen(**args)


@pytest.mark.parametrize("change", ["censor", "overlap", "seam", "tail", "identity", "receipt"])
def test_consistent_outer_digest_is_not_sufficient(change):
    with pytest.raises(ValueError):
        load_frozen(**_export(change))
