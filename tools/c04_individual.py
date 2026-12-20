"""Offline individual QA11. Trusted custodian verifies the private inputs first."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from time import time

from tools.c04_quality import Image, _sheet, verify_selection


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key")
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)


def prepare(record):
    """Check a previously authenticated snapshot, never grant access."""
    images = [Image(**item) for item in record["images"]]
    plan = record["frozen"]
    verify_selection(images, plan)
    classes = record["classes"]
    if (type(classes) is not list or len(classes) != 14
            or not all(type(c) is str and re.fullmatch(r"[\w -]{1,48}", c)
                       and c.strip() == c and c != "Ignorar" for c in classes)
            or len(set(classes)) != 14):
        raise ValueError("Invalid vocabulary")
    person = record["reviewer"]
    if type(person) is not str or not re.fullmatch(r"[\w-]{1,64}", person):
        raise ValueError("Missing reviewer alias")
    if record["mode"] != "individual" or record["verified"] is not True:
        raise PermissionError("Requires verified individual custody")
    grants = record["grants"]
    if type(grants) is not dict or set(grants) != set(plan):
        raise PermissionError("Expected grants for the exact selection")
    now = time()
    index = {i.digest: i for i in images}
    items = []
    for digest in plan:
        grant = grants[digest]
        if (grant["authorized"] is not True or grant["reviewer"] != person
                or grant["mode"] != "individual"
                or type(grant["expires"]) is not int or not now < grant["expires"] <= 2**53//1000
                or grant["exposure"] not in ("known", "uncertain", "none_verified")):
            raise PermissionError("Invalid individual authorization")
        image = index[digest]
        items.append(dict(digest=digest, width=image.width, height=image.height,
                          exposure=grant["exposure"]))
    stamp = sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(schema="qa11-individual-v1", mode="individual", independent=False,
                reviewer=person, classes=classes, items=items, snapshot=stamp,
                expires=min(g["expires"] for g in grants.values()))


def render(record):
    config = json.dumps(prepare(record), ensure_ascii=True).replace("<", "\\u003c")
    return Path(__file__).with_suffix(".html").read_text(encoding="utf-8").replace("__CONFIG__", config)


def inspect_review(record, submission):
    """Validate coverage only. Receipt, identity and adjudication remain external."""
    cfg = prepare(record)
    if set(submission) != {"config", "rows"} or json.dumps(
            submission["config"], sort_keys=True) != json.dumps(cfg, sort_keys=True):
        raise ValueError("Different individual session")
    rows = submission["rows"]
    if type(rows) is not list or len(rows) != 11:
        raise ValueError("Expected eleven positions")
    images = {x["digest"]: Image(**x) for x in record["images"]}
    sheets = {}
    for item, row in zip(cfg["items"], rows):
        if row is None:
            continue
        if (type(row) is not dict or set(row) != {"digest", "decision", "boxes", "note"}
                or row["digest"] != item["digest"]):
            raise ValueError("Wrong individual row")
        digest = item["digest"]
        sheets[digest] = _sheet(images[digest], tuple(cfg["classes"]), row)
    return sheets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--emit", type=Path)
    action.add_argument("--check", type=Path)
    args = parser.parse_args()
    record = read(args.record)
    if args.emit:
        page = render(record)
        with os.fdopen(os.open(args.emit, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600),
                       "w", encoding="utf-8") as out:
            out.write(page)
        print("Visor individual creado. Sin imágenes ni respuestas.")
    else:
        sheets = inspect_review(record, read(args.check))
        pending = 11 - sum(not s.unresolved for s in sheets.values())
        print(f"Individual · {len(sheets)}/11 recibidas · {pending} pendientes · sin adjudicar")
        if pending:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
