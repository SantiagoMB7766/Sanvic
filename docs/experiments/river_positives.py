"""Bounded acquisition of source-reviewed plastic-bottle positive candidates.

No publication of images, paths, EXIF, source labels or predictions.
The source taxonomy is narrower than COCO Bottle; never use as exhaustive
class references. All samples are exploratory; no reserved test is opened.
"""
import hashlib
import io
import json
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from xml.etree import ElementTree

import cv2
import numpy as np
from sanvic.corpus_audit import audit_corpus
from sanvic.corpus_media import verify_media
from sanvic.prepare_image_corpus import prepare_images

UPSTREAM = "m0-n/Plastic-Bottles-Dataset"
REF = "76b84abc4c8180f7ee0a67abfee917185d925776"
MAX_IMAGE = 8 * 1024**2
MAX_XML = 256 * 1024
MAX_TOTAL = 128 * 1024**2
ROOT = Path(sys.argv[1])
ROOT.mkdir(exist_ok=False)
SOURCE = ROOT / "source"
SOURCE.mkdir()
# Country groupings from the upstream README; conservative grouping rather
# than claiming separate sessions / photographers are independent.
GROUPS = (
    (1, 2),
    (3, 16, 23),
    (4, 5, 8, 17, 24, 25, 26, 27, 28, 29),
    (6, 7, 10, 13, 14, 15, 21, 22, 34),
    (9,),
    (11, 12, 19, 20, 30),
    (18, 31, 32, 33),
)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

opener = urllib.request.build_opener(NoRedirect())
spent = 0

def read(url, limit):
    global spent
    cap = min(limit, MAX_TOTAL-spent)
    if cap <= 0:
        raise ValueError("budget")
    with opener.open(urllib.request.Request(url, headers={"User-Agent":"Sanvic public research audit"}), timeout=15) as f:
        data = f.read(cap + 1)
    spent += len(data)
    if len(data) > cap:
        raise ValueError("budget")
    return data

tree_raw = read(f"https://api.github.com/repos/{UPSTREAM}/git/trees/{REF}?recursive=1", 2*1024**2)
tree = json.loads(tree_raw)
assert tree["truncated"] is False
blobs = {e["path"]:e for e in tree["tree"] if e["type"]=="blob"}
assert len(blobs) == sum(e["type"]=="blob" for e in tree["tree"])

def session(path):
    m = re.match(r"^([0-9]{3})-[^/]+/[^/]+$", path)
    return int(m.group(1)) if m else None

pairs = defaultdict(list)
for path,e in blobs.items():
    if PurePosixPath(path).suffix.lower() != ".jpg":
        continue
    sid = session(path)
    if sid not in {i for group in GROUPS for i in group}:
        continue
    xml = str(PurePosixPath(path).with_suffix(".xml"))
    if xml not in blobs or not (0 < e["size"] <= MAX_IMAGE and 0 < blobs[xml]["size"] <= MAX_XML):
        continue
    pairs[sid].append((path,xml))

def order_key(value):
    return hashlib.sha256(("sanvic-river-dev-r1:"+str(value)).encode()).hexdigest()

selected = []
for g,sessions in enumerate(GROUPS):
    options = sorted((s for s in sessions if pairs[s]), key=order_key)
    for s in options[:2]:
        selected.append((g,s,*min(pairs[s],key=order_key)))
    if len(options)==1 and len(pairs[options[0]])>1:
        s=options[0]
        selected.append((g,s,*sorted(pairs[s],key=order_key)[1]))
assert len(selected) == 14
def fetch_blob(path, limit):
    e=blobs[path]
    data=read(f"https://raw.githubusercontent.com/{UPSTREAM}/{REF}/"+quote(path,safe="/"),limit)
    git_sha=hashlib.sha1(f"blob {len(data)}\0".encode()+data, usedforsecurity=False).hexdigest()
    if len(data)!=e["size"] or git_sha!=e["sha"]:
        raise ValueError("source_blob_mismatch")
    return data

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
counts=Counter()
groups=Counter()
sessions=set()
accepted=[]
seen_bytes=set()
seen_pixels=set()
box_areas=[]
for g,s,ip,xp in selected:
    counts["attempted"]+=1
    try:
        raw=fetch_blob(ip,MAX_IMAGE)
        xml=fetch_blob(xp,MAX_XML)
    except (OSError,ValueError):
        counts["transfer_or_integrity_reject"]+=1
        continue
    counts["exact_pairs"]+=1
    # Deny declarations (no DTD/entity expansion); no XML or EXIF in logs.
    if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
        counts["xml_reject"]+=1
        continue
    try:
        node=ElementTree.fromstring(xml)
        if node.tag!="annotation" or node.get("verified")!="yes":
            raise ValueError
        w,h=int(node.findtext("size/width")),int(node.findtext("size/height"))
        if min(w,h)<=0 or w*h>20_000_000 or max(w,h)>10_000:
            raise ValueError
        # Filename is only compared in memory, never printed.
        if node.findtext("filename")!=PurePosixPath(ip).name:
            raise ValueError
        boxes=[]
        for obj in node.findall("object"):
            if obj.findtext("name")!="Plastic Bottle":
                raise ValueError
            # Preserve source's integer coordinate convention. Because the
            # exact VOC boundary convention is not established, do not claim
            # final coordinate semantics or perform inference.
            x1,y1,x2,y2=[int(obj.findtext("bndbox/"+k)) for k in ("xmin","ymin","xmax","ymax")]
            if not (0<=x1<x2<=w and 0<=y1<y2<=h):
                raise ValueError
            boxes.append([x1/w,y1/h,x2/w,y2/h])
        if not boxes or len(boxes)!=len({tuple(b) for b in boxes}) or len(boxes)>500:
            raise ValueError
    except (ValueError,TypeError,ElementTree.ParseError):
        counts["xml_reject"]+=1
        continue
    if not raw.startswith(b"\xff\xd8"):
        counts["jpeg_reject"]+=1
        continue
    try:
        encoded=np.frombuffer(raw,np.uint8)
        native=cv2.imdecode(encoded,cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION)
        upright=cv2.imdecode(encoded,cv2.IMREAD_COLOR)
    except cv2.error:
        counts["jpeg_reject"]+=1
        continue
    if native is None or upright is None:
        counts["jpeg_reject"]+=1
        continue
    native_match=native.shape[:2]==(h,w)
    upright_match=upright.shape[:2]==(h,w)
    counts[f"dimensions_native_{native_match}_upright_{upright_match}"]+=1
    if native.shape!=upright.shape or not np.array_equal(native,upright):
        # Even a 180-degree change can preserve dimensions. Avoid guessing
        # which coordinate frame the labels use.
        counts["orientation_difference"]+=1
        continue
    if not native_match:
        counts["dimension_reject"]+=1
        continue
    sha=hashlib.sha256(raw).hexdigest()
    pix=hashlib.sha256(native.tobytes()).hexdigest()
    if sha in seen_bytes or pix in seen_pixels:
        counts["exact_duplicate"]+=1
        continue
    seen_bytes.add(sha)
    seen_pixels.add(pix)
    sid=f"s{len(accepted):04d}"
    name=sid+".jpg"
    (SOURCE/name).write_bytes(raw)
    accepted.append((sid,f"g{g:02d}",name,sha,boxes))
    groups[g]+=1
    sessions.add(s)
    box_areas.extend((b[2]-b[0])*(b[3]-b[1]) for b in boxes)
    counts["structural_candidate"]+=1

def jsonl(seq):
    return ("\n".join(json.dumps(x,separators=(",",":"),allow_nan=False) for x in seq)+"\n").encode()

result=None
if accepted:
    manifest=jsonl([{"kind":"corpus_manifest","schema_version":1}]+[
      {"kind":"session","session_id":s,"group_id":g,"partition":"train","frame_count":1,"video_sha256":d}
      for s,g,n,d,b in accepted]+[{"kind":"end","sessions":len(accepted)}])
    index=jsonl([{"kind":"media_index","schema_version":1}]+[
      {"kind":"media","session_id":s,"relative_path":n} for s,g,n,d,b in accepted]+[{"kind":"end","sessions":len(accepted)}])
    # Provisional structural projection only: NOT exhaustive COCO Bottle.
    labels=jsonl([{"kind":"manifest","schema_version":1,"role":"reference","metadata":{"scope":"source_plastic_bottle_positive_only_provisional"}}]+[
      {"kind":"frame","session_id":s,"frame_index":0,"objects":[{"class_id":39,"box":box} for box in boxes]}
      for s,g,n,d,boxes in accepted]+[{"kind":"end","records":len(accepted)}])
    source_check=verify_media(io.BytesIO(manifest),io.BytesIO(index),SOURCE,max_file_bytes=MAX_IMAGE,max_total_bytes=MAX_TOTAL)
    prep=prepare_images(io.BytesIO(manifest),io.BytesIO(index),SOURCE,ROOT/"prepared",max_images=14,max_file_bytes=MAX_IMAGE,max_total_bytes=MAX_TOTAL)
    out=ROOT/"prepared"
    with (out/"manifest.jsonl").open("rb") as f,(out/"media-index.jsonl").open("rb") as g:
        prepared_check=verify_media(f,g,out)
    with (out/"manifest.jsonl").open("rb") as f:
        audit=audit_corpus(f,io.BytesIO(labels))
    assert source_check["sessions_verified"]==prepared_check["sessions_verified"]==len(accepted)
    assert prepared_check["manifest_sha256"]==audit["manifest_sha256"]
    parity=0
    for i,(_,_,name,_,_) in enumerate(accepted):
        im=cv2.imdecode(np.frombuffer((SOURCE/name).read_bytes(),np.uint8),cv2.IMREAD_COLOR)
        png=cv2.imdecode(np.frombuffer((out/"images"/f"frame_{i:012d}.png").read_bytes(),np.uint8),cv2.IMREAD_COLOR)
        nh,nw=png.shape[:2]
        expect=im if im.shape[:2]==(nh,nw) else cv2.resize(im,(nw,nh),interpolation=cv2.INTER_AREA)
        assert np.array_equal(expect,png)
        parity+=1
    train=audit["partitions"]["train"]
    assert train["declared_frames"]==train["annotated_frames"]==len(accepted)
    assert train["negative_sessions"]==0
    result={"prepared":prep["images"],"source_bytes":prep["source_bytes"],"png_bytes":prep["png_bytes"],
       "pixel_parity":parity,"country_groups_declared":len(groups),"source_sessions_declared":len(sessions),
       "positive_frames":len(accepted),"source_boxes":len(box_areas),"box_area_fraction_min":min(box_areas),
       "box_area_fraction_max":max(box_areas),"boxes_below_0_1_percent":sum(a<.001 for a in box_areas),
       "manifest_sha256":audit["manifest_sha256"],"reference_sha256":audit["annotation_sha256"]}
print("RIVER_POSITIVE_RESULT",json.dumps({"source_revision":REF,"source_tree_sha256":hashlib.sha256(tree_raw).hexdigest(),
      "available_paired_sessions":len(pairs),"eligible_pairs":sum(len(v) for v in pairs.values()),
      "selected":len(selected),"selection_sha256":hashlib.sha256(jsonl([[g,s,blobs[p]["sha"],blobs[x]["sha"]] for g,s,p,x in selected])).hexdigest(),
      "counts":dict(counts),"prepared":result,"transferred_bytes":spent,"scope":"positive_only_plastic_bottle_not_exhaustive_COCO",
      "human_review_source_declared":True,"sanvic_human_review":False,"rights_final":False,
      "representative":False,"test_opened":False,"inferences":0,"published_media":0},sort_keys=True,allow_nan=False),flush=True)
