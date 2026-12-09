"""Use only the six upstream train RGB viewer JPEGs, not upstream test.

Source: Younes & Asfour, KITchen (CC BY-SA 4.0), published viewer export.
The annotations are source product instances, not exhaustive COCO Bottle.
The partial reference is never used for inference or final evaluation.
"""
import hashlib
import io
import json
import sys
import urllib.request
from pathlib import Path
import cv2
import numpy as np
from sanvic.corpus_audit import audit_corpus
from sanvic.corpus_media import verify_media
from sanvic.prepare_image_corpus import prepare_images

BASE="https://raw.githubusercontent.com/KITchen-Dataset/KITchen/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6/"
FILES={
    "016892":("1ebbfc777c03dcda9c7737b051c1c75a3e72b6c9",234591),
    "035813":("ccff69673c9624393f73749ea6c0e34b21dcbdad",251924),
    "021209":("93f42c9ac4958079a51c92c91bbb0416269c44be",268961),
    "059563":("292343a6bffb35bd5b1133e50e5f21e5725f31ee",234471),
    "034293":("681dc4192de9e92840b888df8588743d28baa7d6",249118),
    "062327":("831be1b5f43279f56aa489912a62f93c0a93eb95",194402),
}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
opener=urllib.request.build_opener(NoRedirect())
def get(path,sha,size):
    with opener.open(urllib.request.Request(BASE+path,headers={"User-Agent":"Sanvic public corpus research"}),timeout=15) as f:
        data=f.read(size+1)
    assert len(data)==size
    assert hashlib.sha1(f"blob {size}\0".encode()+data,usedforsecurity=False).hexdigest()==sha
    return data
meta=get("data/explorer_frames.json","998b9663f38fa3efb776477f0fcbc5267e0dd25e",89271)
j=json.loads(meta)
assert j["classes"][108]=="LivioSunflowerOil"
assert j["camera"]["w"]==1920 and j["camera"]["h"]==1080
frames={f["stem"]:f for f in j["frames"] if f["split"]=="train"}
assert set(frames)==set(FILES)
assert sum(f["split"]=="test" for f in j["frames"])==3
root=Path(sys.argv[1])
root.mkdir(exist_ok=False)
source=root/"source"
source.mkdir()
cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
entries=[]
refs=[]
all_boxes=0
all_classes=set()
positive=0
boxes_count=0
seen=set()
def jl(rows):
    return ("\n".join(json.dumps(x,separators=(",",":"),allow_nan=False) for x in rows)+"\n").encode()
for i,(stem,(blob,size)) in enumerate(sorted(FILES.items())):
    row=frames[stem]
    data=get("static/samples/"+stem+".jpg",blob,size)
    assert data.startswith(b"\xff\xd8")
    a=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION)
    b=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    assert a is not None and b is not None and a.shape==(1080,1920,3) and np.array_equal(a,b)
    pix=hashlib.sha256(a.tobytes()).hexdigest()
    assert pix not in seen
    seen.add(pix)
    sid=f"k{i:03d}"
    name=sid+".jpg"
    (source/name).write_bytes(data)
    entries.append((sid,name,hashlib.sha256(data).hexdigest()))
    objs=[]
    for o in row["objects"]:
        assert o["ok"] is True and type(o["c"]) is int and 0<=o["c"]<len(j["classes"])
        cx,cy,w,h=o["b"]
        x1,y1,x2,y2=cx-w/2,cy-h/2,cx+w/2,cy+h/2
        # Source web labels were rounded to four decimals. Clip only
        # rounding artefacts within 1e-4; larger discrepancy fails closed.
        assert -.0001<=x1<x2<=1.0001 and -.0001<=y1<y2<=1.0001
        all_classes.add(o["c"])
        all_boxes+=1
        if o["c"]==108:
            objs.append({"class_id":39,"box":[max(0,x1),max(0,y1),min(1,x2),min(1,y2)]})
    if objs:
        positive+=1
        boxes_count+=len(objs)
        # Partial oil-product candidate only. Missing reference for frames
        # without this SKU is intentional: no asserted Bottle negatives.
        refs.append({"kind":"frame","session_id":sid,"frame_index":0,"objects":objs})
manifest=jl([{"kind":"corpus_manifest","schema_version":1}]+[
 {"kind":"session","session_id":s,"group_id":"kitchen-lab","partition":"train","frame_count":1,"video_sha256":d}
 for s,n,d in entries]+[{"kind":"end","sessions":len(entries)}])
index=jl([{"kind":"media_index","schema_version":1}]+[
 {"kind":"media","session_id":s,"relative_path":n} for s,n,d in entries]+[{"kind":"end","sessions":len(entries)}])
labels=jl([{"kind":"manifest","schema_version":1,"role":"reference","metadata":{"scope":"source_oil_product_only_provisional_not_exhaustive_bottle"}}]+refs+[{"kind":"end","records":len(refs)}])
verified=verify_media(io.BytesIO(manifest),io.BytesIO(index),source)
prep=prepare_images(io.BytesIO(manifest),io.BytesIO(index),source,root/"prepared",max_images=6)
out=root/"prepared"
with (out/"manifest.jsonl").open("rb") as f,(out/"media-index.jsonl").open("rb") as g:
    pcheck=verify_media(f,g,out)
with (out/"manifest.jsonl").open("rb") as f:
    audit=audit_corpus(f,io.BytesIO(labels))
assert verified["sessions_verified"]==pcheck["sessions_verified"]==6
assert pcheck["manifest_sha256"]==audit["manifest_sha256"]
for i,(_,name,_) in enumerate(entries):
    a=cv2.imdecode(np.frombuffer((source/name).read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    b=cv2.imdecode(np.frombuffer((out/"images"/f"frame_{i:012d}.png").read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    assert np.array_equal(cv2.resize(a,(b.shape[1],b.shape[0]),interpolation=cv2.INTER_AREA),b)
p=audit["partitions"]["train"]
assert p["declared_frames"]==6 and p["annotated_frames"]==positive and p["negative_sessions"]==0
print("KITCHEN_DEV_RESULT",json.dumps({"source_revision":"2f635dbb74e95ff9c5e3e06eec01e6fd013923e6",
 "source_images":6,"source_labels":all_boxes,"source_product_classes":len(all_classes),
 "source_flags_confirmed":all_boxes,"upstream_test_images_excluded":3,"source_bytes":prep["source_bytes"],
 "png_bytes":prep["png_bytes"],"pixel_parity":6,"source_sequences":len({f["seq"] for f in frames.values()}),
 "conservative_groups":1,"oil_positive_candidates":positive,"oil_boxes":boxes_count,
 "unannotated_bottle_frames":6-positive,"verified_bottle_negatives":0,
 "manifest_sha256":audit["manifest_sha256"],"reference_sha256":audit["annotation_sha256"],
 "human_review_sanvic":False,"test_opened":False,"inference":0,"media_published":0},sort_keys=True),flush=True)
