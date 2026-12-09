"""One-off screening of official OID validation annotations; no images or personal metadata exported."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys
from urllib.parse import urlsplit

from sanvic.open_images_candidates import select_candidates, IMAGE_ID
from sanvic.open_images_metadata import build_review_queue, DECLARED_LICENSES, _web_url

root = Path(sys.argv[1])
files = {name: root / f"{name}.csv" for name in ("classes", "boxes", "labels", "metadata")}
for p in files.values():
    if not 0 < p.stat().st_size <= 128 * 1024**2:
        raise ValueError("Invalid source size")
def fingerprint(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
expected = {"boxes":"d8bbd59410af14835d7733165a7bb8a3f0213981b22dd5077b0b9f7878991ff2","classes":"2fa47fb1b87e71c90b9fbee2dc1184eb8c59601bb811ea4424b200653cedff8e","labels":"d5ff236d3cdbba36dac1ee6f7fdf9a26934205cbec5b933b0872722e2b6d3417","metadata":"ed93a0e121fe345effdfc7359b848dbc64a1ff6778c8c73563157cb500b33a17"}
if {k: fingerprint(p) for k,p in files.items()} != expected:
    raise ValueError("Source snapshot changed")
with files["classes"].open(encoding="utf-8", newline="") as stream:
    classes = defaultdict(list)
    for row in csv.reader(stream, strict=True):
        if len(row) != 2:
            raise ValueError("Invalid class dictionary")
        classes[row[1]].append(row[0])
    bottle, = classes["Bottle"]
    person, = classes["Person"]
    face, = classes["Human face"]
with files["boxes"].open("rb") as stream:
    selected = select_candidates(stream, [bottle], per_class=1000, max_rows=2_000_000)
raw_ids = set(selected["classes"][0]["image_ids"])
with (root / "candidates.json").open("w", encoding="utf-8") as out:
    json.dump(selected, out)
with (root / "candidates.json").open("rb") as c, files["metadata"].open("rb") as m:
    queue = build_review_queue(c, m, subset="validation", max_rows=100_000)
positive_metadata = {r["image_id"] for r in queue["entries"] if r["status"] == "manual_review_required"}

verified = defaultdict(set)
label_rows = 0
with files["labels"].open(encoding="utf-8", newline="") as stream:
    reader = csv.DictReader(stream, strict=True)
    if not {"ImageID", "LabelName", "Source", "Confidence"}.issubset(reader.fieldnames or []):
        raise ValueError("Invalid label header")
    for row in reader:
        label_rows += 1
        if label_rows > 10_000_000:
            raise ValueError("Label row budget exceeded")
        if row["LabelName"] not in (bottle, person, face):
            continue
        if (row["Source"] not in ("verification", "crowdsource-verification")
                or row["Confidence"] not in ("0", "1")
                or not IMAGE_ID.fullmatch(row["ImageID"])):
            raise ValueError("Invalid human label")
        verified[row["ImageID"], row["LabelName"]].add(row["Confidence"])

bottle_boxes = Counter()
ambiguous = set()
person_boxes = set()
difficult = set()
with files["boxes"].open(encoding="utf-8", newline="") as stream:
    reader = csv.DictReader(stream, strict=True)
    for row in reader:
        ident, label = row["ImageID"], row["LabelName"]
        if label in (person, face):
            person_boxes.add(ident)
        if label != bottle:
            continue
        bottle_boxes[ident] += 1
        flags = tuple(row[name] for name in ("IsOccluded", "IsTruncated", "IsGroupOf", "IsDepiction", "IsInside"))
        if any(f != "0" for f in flags[2:]):
            ambiguous.add(ident)
        if any(f != "0" for f in flags[:2]):
            difficult.add(ident)

def no_positive_person_label(ident):
    return (ident not in person_boxes and "1" not in verified.get((ident, person), ())
            and "1" not in verified.get((ident, face), ()))

def explicit_no_person(ident):
    return no_positive_person_label(ident) and verified.get((ident, person)) == {"0"}

positive = {i for i in raw_ids & positive_metadata
            if verified.get((i, bottle)) == {"1"} and i not in ambiguous
            and no_positive_person_label(i)}
negative = {i for (i, label), values in verified.items()
            if label == bottle and values == {"0"} and i not in bottle_boxes
            and no_positive_person_label(i)}
assert positive.isdisjoint(negative)
# Same public metadata snapshot, no network visits, no proof of rights.
review = {"positive": {}, "negative": {}}
seen = set()
rejection = {"positive": Counter(), "negative": Counter()}
legacy_http = Counter()
with files["metadata"].open(encoding="utf-8", newline="") as stream:
    reader = csv.DictReader(stream, strict=True)
    for row in reader:
        ident = row["ImageID"]
        kind = "positive" if ident in positive else "negative" if ident in negative else None
        if kind is None:
            continue
        if ident in seen:
            raise ValueError("Duplicate selected metadata")
        seen.add(ident)
        # Metadata only: HTTP declarations are not fetched. A source must later
        # be resolved and its rights and exact bytes reviewed independently.
        rotation = row["Rotation"]
        reasons = []
        if row["Subset"] != "validation":
            reasons.append("subset")
        if row["License"] not in DECLARED_LICENSES:
            reasons.append("declared_license")
        if not row["Author"].strip() or not _web_url(row["AuthorProfileURL"]):
            reasons.append("author_or_profile")
        if not _web_url(row["OriginalLandingURL"]) or not _web_url(row["OriginalURL"]):
            reasons.append("source_url_syntax")
        if rotation not in ("0", "0.0"):
            reasons.append("rotation_nonzero_or_unknown")
        if not row["OriginalLandingURL"].startswith("https://") or not row["OriginalURL"].startswith("https://"):
            legacy_http[kind] += 1
        if reasons:
            rejection[kind].update(reasons)
            continue
        # Merge HTTP and HTTPS variants of a declared profile conservatively.
        url = urlsplit(row["AuthorProfileURL"])
        review[kind][ident] = (url.hostname.lower(), url.path.rstrip("/"))

def report(kind, source_ids):
    rows = review[kind]
    strict = {i for i in rows if explicit_no_person(i)}
    return {"label_candidates": len(source_ids), "metadata_eligible": len(rows), "metadata_rejection_reasons": dict(rejection[kind]), "legacy_http_declarations": legacy_http[kind],
            "author_profile_groups": len(set(rows.values())),
            "explicit_person_negative": len(strict),
            "explicit_person_negative_groups": len({rows[i] for i in strict}),
            "difficult_box_candidates": len(set(rows) & difficult) if kind == "positive" else None,
            "bottle_boxes": sum(bottle_boxes[i] for i in rows) if kind == "positive" else None}
# Reproducible sample without releasing the IDs. One per profile across both labels.
picked = {}
used = set()
for kind in ("positive", "negative"):
    rows = review[kind]
    order = sorted(rows, key=lambda i: (not explicit_no_person(i), hashlib.sha256(("sanvic-oid-bottle-r1:"+i).encode()).hexdigest()))
    group = []
    for ident in order:
        if rows[ident] in used:
            continue
        used.add(rows[ident])
        group.append(ident)
        if len(group) == 40:
            break
    picked[kind] = group
summary = {"scope": "upstream_validation_exploratory_annotation_screen_not_sanvic_test",
           "target": "Bottle", "target_mid": bottle, "coco_id": 39,
           "source_sha256": {k: fingerprint(p) for k, p in files.items()},
           "source_bytes": {k: p.stat().st_size for k, p in files.items()},
           "box_rows_scanned": selected["rows_scanned"], "human_label_rows_scanned": label_rows,
           "positive_selector": {"eligible_box_rows": selected["classes"][0]["eligible_box_rows"],
                                 "excluded_box_rows": selected["classes"][0]["excluded_box_rows"],
                                 "selected_ids_count": len(raw_ids),
                                 "positive_metadata_manual_review": len(positive_metadata)},
           "positive": report("positive", positive), "negative": report("negative", negative),
           "selected_provisional": {k: len(v) for k, v in picked.items()},
           "selected_profiles_disjoint": True,
           "selection_sha256": hashlib.sha256(json.dumps(picked,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
           "images_downloaded": 0, "native_inferences": 0, "rights_verified": False,
           "hierarchy_resolved": False, "no_people_verified": False, "independence_verified": False,
           "human_annotations_source_only": True, "representative": False}
print("OID_BOTTLE_SCREEN", json.dumps(summary, sort_keys=True, allow_nan=False), flush=True)
