"""Temporary acquisition and class-scoped structural audit; no raw data exported."""
import base64
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
import runpy
import sys
import urllib.error
import urllib.request

import cv2
import numpy as np
from sanvic.corpus_audit import audit_corpus
from sanvic.corpus_media import verify_media
from sanvic.prepare_image_corpus import prepare_images

root = Path(sys.argv[1])
state = runpy.run_path(str(Path(__file__).with_name("oid_bottle_screen.py")))
assert state["summary"]["selection_sha256"] == "6c4e73233200005d10d97198aadfbb2a482fc0b197d008848d78c837c1ce382a"
assert state["summary"]["selected_provisional"] == {"positive": 40, "negative": 40}
picked, bottle, person, face = (state[k] for k in ("picked", "bottle", "person", "face"))
selected = {i: k for k, ids in picked.items() for i in ids}
hierarchy_file = root / "hierarchy.json"
assert 0 < hierarchy_file.stat().st_size <= 1024**2
assert hashlib.sha256(hierarchy_file.read_bytes()).hexdigest() == "a28f06e83c8378c4285d92d768ceda7568a48cac3c02994b6c346df804e7d612"
hierarchy = json.loads(hierarchy_file.read_bytes())
children = defaultdict(set)
nodes = set()
def visit(node, depth=0):
    if depth > 64 or not isinstance(node, dict):
        raise ValueError("Invalid hierarchy")
    mid = node["LabelName"]
    nodes.add(mid)
    for child in node.get("Subcategory", []):
        children[mid].add(child["LabelName"])
        visit(child, depth + 1)
    for part in node.get("Part", []):
        visit(part, depth + 1)  # part-of is NOT an is-a edge
visit(hierarchy)
def descendants(mid):
    if mid not in nodes:
        raise ValueError("Unknown hierarchy root")
    pending, found = [mid], set()
    while pending:
        label = pending.pop()
        if label not in found:
            found.add(label)
            pending.extend(children[label])
    return found
target = descendants(bottle)
people = descendants(person) | descendants(face)
verified = defaultdict(set)
with (root / "labels.csv").open(newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f, strict=True):
        ident, label = row["ImageID"], row["LabelName"]
        if ident in selected and label in target | people:
            if row["Source"] not in ("verification", "crowdsource-verification") or row["Confidence"] not in ("0", "1"):
                raise ValueError("Invalid verification")
            verified[ident, label].add(row["Confidence"])
references = defaultdict(list)
bad = defaultdict(set)
with (root / "boxes.csv").open(newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f, strict=True):
        ident, label = row["ImageID"], row["LabelName"]
        if ident not in selected:
            continue
        if label in people:
            bad[ident].add("human_hierarchy_box")
        if label not in target:
            continue
        if label != bottle:
            bad[ident].add("target_descendant_box_requires_review")
            continue
        if any(row[k] != "0" for k in ("IsGroupOf", "IsDepiction", "IsInside")):
            bad[ident].add("ambiguous_box")
            continue
        x1, y1, x2, y2 = (float(row[k]) for k in ("XMin", "YMin", "XMax", "YMax"))
        if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1 and row["Confidence"] == "1"):
            raise ValueError("Invalid box")
        box = [x1, y1, x2, y2]
        if box in references[ident]:
            bad[ident].add("duplicate_box")
        references[ident].append(box)
metadata = {}
with (root / "metadata.csv").open(newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f, strict=True):
        if row["ImageID"] in selected:
            metadata[row["ImageID"]] = row
excluded = {"positive": Counter(), "negative": Counter()}
eligible = {"positive": [], "negative": []}
for ident, kind in selected.items():
    reasons = bad[ident]
    if verified[ident, person] != {"0"}:
        reasons.add("no_explicit_person_negative")
    if any("1" in verified[ident, h] for h in people):
        reasons.add("human_hierarchy_positive")
    if any("1" in verified[ident, h] for h in target - {bottle}):
        reasons.add("target_descendant_positive_requires_review")
    if kind == "positive":
        if verified[ident, bottle] != {"1"} or not references[ident]:
            reasons.add("positive_not_supported")
    elif verified[ident, bottle] != {"0"} or references[ident]:
        reasons.add("negative_contradiction")
    if reasons:
        excluded[kind].update(reasons)
    else:
        eligible[kind].append(ident)
# The host and path are constructed from validated IDs; no untrusted source URL
# is followed by the mirror downloader. The mirror does not follow redirects.
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
opener = urllib.request.build_opener(NoRedirect())
max_file = 8 * 1024**2
max_total = 128 * 1024**2
spent = 0
def read_bounded(url):
    global spent
    if spent >= max_total:
        raise ValueError("total_budget")
    with opener.open(urllib.request.Request(url, headers={"User-Agent": "Sanvic corpus research"}), timeout=12) as res:
        budget = min(max_file, max_total - spent)
        data = bytearray()
        while True:
            chunk = res.read(min(65536, budget + 1 - len(data)))
            if not chunk:
                break
            spent += len(chunk)
            data.extend(chunk)
            if len(data) > budget:
                raise ValueError("byte_budget")
    return bytes(data)
def decode(data):
    if data[:2] != b"\xff\xd8":
        return None
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
source = root / "source"
source.mkdir()
counts = {"positive": Counter(), "negative": Counter()}
seen_bytes = set()
seen_pixels = set()
rows = []
all_mirror = []
for kind, ids in eligible.items():
    for ident in ids:
        c = counts[kind]
        c["attempted"] += 1
        assert state["IMAGE_ID"].fullmatch(ident)
        md = metadata[ident]
        try:
            expected_md5 = base64.b64decode(md["OriginalMD5"], validate=True)
            expected_size = int(md["OriginalSize"])
            assert len(expected_md5) == 16 and expected_size > 0
        except (ValueError, AssertionError):
            c["invalid_origin_receipt"] += 1
            continue
        try:
            raw = read_bounded("https://open-images-dataset.s3.amazonaws.com/validation/" + ident + ".jpg")
        except (OSError, ValueError):
            c["mirror_unavailable_or_budget"] += 1
            continue
        c["mirror_downloaded"] += 1
        try:
            image = decode(raw)
        except cv2.error:
            image = None
        if image is None or image.shape[0] * image.shape[1] > 20_000_000:
            c["mirror_decode_rejected"] += 1
            continue
        c["mirror_decoded"] += 1
        mirror_shape = image.shape
        mirror_pixels = hashlib.sha256(image.tobytes()).hexdigest()
        mirror_digest = hashlib.sha256(raw).hexdigest()
        all_mirror.append([kind, mirror_digest, list(mirror_shape)])
        exact = len(raw) == expected_size and hashlib.md5(raw, usedforsecurity=False).digest() == expected_md5
        c["mirror_matches_origin" if exact else "mirror_differs_origin"] += 1
        # The CVDF copy is the distributed annotated image, not necessarily
        # the source original. This projection is for structural review only.
        if mirror_digest in seen_bytes or mirror_pixels in seen_pixels:
            c["duplicate_exact"] += 1
            continue
        seen_bytes.add(mirror_digest)
        seen_pixels.add(mirror_pixels)
        sid = f"s{len(rows):04d}"
        name = sid + ".jpg"
        (source / name).write_bytes(raw)
        rows.append((sid, name, mirror_digest, kind, references[ident]))
        c["mirror_structural_candidate"] += 1
# No validation/test split or general all-COCO annotation claim.
# Audit a temporary projection of only verified Bottle labels using existing
# data code. A negative in this projection is not an all-class negative.
def jsonl(seq):
    return ("\n".join(json.dumps(x, separators=(",", ":"), allow_nan=False) for x in seq) + "\n").encode()
assert len(all_mirror) == 46
assert hashlib.sha256(jsonl(all_mirror)).hexdigest() == "5a2046d712376b568c879b88bbdb4aaa913802856256f03c3e44b53b32bac829"
result = None
if rows:
    manifest = jsonl([{"kind":"corpus_manifest","schema_version":1}] + [
        {"kind":"session","session_id":s,"group_id":s,"partition":"train","frame_count":1,"video_sha256":d}
        for s,n,d,k,boxes in rows] + [{"kind":"end","sessions":len(rows)}])
    index = jsonl([{"kind":"media_index","schema_version":1}] + [
        {"kind":"media","session_id":s,"relative_path":n} for s,n,d,k,boxes in rows] + [{"kind":"end","sessions":len(rows)}])
    labels = jsonl([{"kind":"manifest","schema_version":1,"role":"reference",
                     "metadata":{"scope":"bottle_only_provisional_source_annotations"}}] + [
        {"kind":"frame","session_id":s,"frame_index":0,"objects":[{"class_id":39,"box":b} for b in boxes]}
        for s,n,d,k,boxes in rows] + [{"kind":"end","records":len(rows)}])
    source_check = verify_media(io.BytesIO(manifest), io.BytesIO(index), source,
                                max_file_bytes=max_file, max_total_bytes=max_total)
    prep = prepare_images(io.BytesIO(manifest), io.BytesIO(index), source, root / "prepared",
                          max_images=80, max_file_bytes=max_file, max_total_bytes=max_total)
    prepared = root / "prepared"
    with (prepared / "manifest.jsonl").open("rb") as f, (prepared / "media-index.jsonl").open("rb") as g:
        prepared_check = verify_media(f, g, prepared)
    with (prepared / "manifest.jsonl").open("rb") as f:
        audit = audit_corpus(f, io.BytesIO(labels))
    assert source_check["sessions_verified"] == prepared_check["sessions_verified"] == len(rows)
    assert prepared_check["manifest_sha256"] == audit["manifest_sha256"]
    resized = unchanged = 0
    for i, (sid, name, digest, kind, boxes) in enumerate(rows):
        original = decode((source / name).read_bytes())
        png = cv2.imdecode(np.frombuffer((prepared / "images" / f"frame_{i:012d}.png").read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        h, w = original.shape[:2]
        nh, nw = png.shape[:2]
        assert max(nh, nw) <= 1280
        assert abs(w * nh - nw * h) <= max(w, h, nw, nh)
        if (h,w) == (nh,nw):
            assert np.array_equal(original,png)
            unchanged += 1
        else:
            assert np.array_equal(cv2.resize(original, (nw,nh), interpolation=cv2.INTER_AREA),png)
            resized += 1
    train = audit["partitions"]["train"]
    assert train["declared_frames"] == train["annotated_frames"] == len(rows)
    assert train["negative_sessions"] == sum(k=="negative" for s,n,d,k,b in rows)
    result = {"prepared":prep["images"], "class_scoped_annotated":train["annotated_frames"],
              "class_scoped_negative":train["negative_sessions"],"bottle_boxes":sum(len(b) for s,n,d,k,b in rows),
              "positive_frames":sum(k=="positive" for s,n,d,k,b in rows),
              "source_bytes":prep["source_bytes"],"png_bytes":prep["png_bytes"],
              "pixel_parity_no_resize":unchanged,"pixel_parity_after_reference_resize":resized,
              "media_hashes_verified":prepared_check["sessions_verified"],
              "manifest_sha256":audit["manifest_sha256"],"reference_sha256":audit["annotation_sha256"],
              "scope":"distributed_mirror_bottle_only_not_final_review"}
print("OID_MEDIA_RESULT", json.dumps({
    "hierarchy_sha256":hashlib.sha256(hierarchy_file.read_bytes()).hexdigest(),
    "bottle_descendant_count":len(target)-1,"human_subcategory_count":len(people),
    "selected":{k:len(v) for k,v in picked.items()},"hierarchy_eligible":{k:len(v) for k,v in eligible.items()},
    "exclusion_reasons":{k:dict(v) for k,v in excluded.items()},
    "acquisition":{k:dict(v) for k,v in counts.items()},
    "transferred_bytes":spent,"mirror_set_sha256":hashlib.sha256(jsonl(all_mirror)).hexdigest(),
    "structural_class_projection":result,"visual_review":False,"rights_verified":False,
    "representative":False,"inferences":0,"published_media":0}, sort_keys=True, allow_nan=False), flush=True)
