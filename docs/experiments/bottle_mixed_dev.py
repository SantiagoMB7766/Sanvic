"""Mixed development diagnostic: four source-annotated positives, six AI-screened negatives.

Source: Christopher Kümmel, Robin Mehlitz, Tom Oberhauser (2017),
https://github.com/devfoo-one/BeerBB-1K at b105166f6d80db18dbe6733ee1aa38150be8e87b.
Source work CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/.
No media or converted annotations are published. AI visual screen is not independent
human review. Six negatives from scikit-image v0.26.0 (CC0 or public domain).
Five conservative groups, train only. Negative references are AI preliminary for Bottle only.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

import cv2
import numpy as np
from sanvic.corpus_audit import audit_corpus
from sanvic.corpus_media import verify_media
from sanvic.prepare_image_corpus import prepare_images
from sanvic.compare_class_projection import compare_class_projection

root = Path(os.environ["RUNNER_TEMP"]) / "beerbb-dev"
root.mkdir()
source = root / "source"
source.mkdir()
upstream = "https://raw.githubusercontent.com/devfoo-one/BeerBB-1K/b105166f6d80db18dbe6733ee1aa38150be8e87b/"
samples = [
    ("0000", "5fe8d3a8f2e3c47265b78f3a3c4266879ea28b95", "8f71efe1aa3b6825427aebbf339e4a3bf2c95bb2", (664,553,47,114)),
    ("0167", "a1ef1d8267fa01053a5af05ce9415ef66d367b75", "6042be2d7bea51eec7ef8d53ab798d298d746cc4", (431,96,152,593)),
    ("0501", "d27ae09035e627ff1062f913e475e8acbcf54667", "6bf611b4188dbf695ca0e641de08c8725b7af5cc", (358,317,58,126)),
    ("0835", "f723aafa8cd2467bf4e7baec7dea385d52184be8", "9acef76f369181c822472078d66d981998ff16cf", (447,59,173,665)),
]
def fetch(path, expected, limit, origin=upstream):
    with urllib.request.urlopen(origin + path, timeout=20) as res:
        if res.geturl() != origin + path:
            raise ValueError("Unexpected source redirect")
        data = res.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError("Source byte budget exceeded")
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
    if blob != expected:
        raise ValueError("Source blob changed")
    return data

def jsonl(rows):
    return ("\n".join(json.dumps(r, separators=(",", ":"), allow_nan=False) for r in rows) + "\n").encode()

readme = fetch("README.md", "8a1f2b197aeaaf9a437e465c0727a70bd73c9541", 32768)
assert b"creativecommons.org/licenses/by-sa/4.0/" in readme
manifest = [{"kind":"corpus_manifest","schema_version":1}]
index = [{"kind":"media_index","schema_version":1}]
labels = [{"kind":"manifest","schema_version":1,"role":"reference",
           "metadata":{"scope":"source_human_positive_boxes_AI_preliminary_bottle_negatives_not_independent_review"}}]
cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
for i,(ident,image_sha,label_sha,expected_box) in enumerate(samples):
    raw = fetch("BeerBB-1K/" + ident + ".jpg",image_sha,2*1024**2)
    annotation = json.loads(fetch("BeerBB-1K/" + ident + ".json",label_sha,8192))
    assert isinstance(annotation,list) and len(annotation)==1
    row = annotation[0]
    assert tuple(row[k] for k in ("x","y","w","h")) == expected_box
    x,y,w,h = expected_box
    assert 0<=x<x+w<=1000 and 0<=y<y+h<=750
    frame = cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    assert frame is not None and frame.shape == (750,1000,3)
    sid = f"s{i:02d}"
    name = sid + ".jpg"
    (source/name).write_bytes(raw)
    manifest.append({"kind":"session","session_id":sid,"group_id":"beerbb-source","partition":"train",
                     "frame_count":1,"video_sha256":hashlib.sha256(raw).hexdigest()})
    index.append({"kind":"media","session_id":sid,"relative_path":name})
    labels.append({"kind":"frame","session_id":sid,"frame_index":0,"objects":[
        {"class_id":39,"box":[x/1000,y/750,(x+w)/1000,(y+h)/750]}]})
negative_samples = [
    ("brick.png","79941ecd6605663c653e03c85b4ca7e59b3c4412","g-textures",512,512),
    ("chelsea.png","fae212d2befa8926f05d7cf06c799f06b81545ab","g-stefan",451,300),
    ("clock_motion.png","3a81bd748692b0c4e3a44199c2c9b872db0e3b73","g-stefan",400,300),
    ("coffee.png","f8350bf7e6e22734667f8c86fd230a741370fbcb","g-rachel",600,400),
    ("grass.png","ad94f989fb34add3e83a98f2232971106a69afda","g-grass",512,512),
    ("gravel.png","bfc8579aea31cb7728fcd3fcfdfb6a9da9759bec","g-textures",512,512),
]
scikit = "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.26.0/src/skimage/data/"
for i,(filename,sha,group,w,h) in enumerate(negative_samples,4):
    raw = fetch(filename,sha,2*1024**2,scikit)
    frame = cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    assert frame is not None and frame.shape == (h,w,3)
    sid = f"s{i:02d}"
    name = sid + ".png"
    (source/name).write_bytes(raw)
    manifest.append({"kind":"session","session_id":sid,"group_id":group,"partition":"train",
                     "frame_count":1,"video_sha256":hashlib.sha256(raw).hexdigest()})
    index.append({"kind":"media","session_id":sid,"relative_path":name})
    labels.append({"kind":"frame","session_id":sid,"frame_index":0,"objects":[]})
manifest.append({"kind":"end","sessions":10})
index.append({"kind":"end","sessions":10})
labels.append({"kind":"end","records":10})
m,ix,ref_data = map(jsonl,(manifest,index,labels))
source_check = verify_media(io.BytesIO(m),io.BytesIO(ix),source)
prepared = root/"prepared"
prep = prepare_images(io.BytesIO(m),io.BytesIO(ix),source,prepared,max_images=10)
with (prepared/"manifest.jsonl").open("rb") as f,(prepared/"media-index.jsonl").open("rb") as g:
    media_check=verify_media(f,g,prepared)
with (prepared/"manifest.jsonl").open("rb") as f:
    audit=audit_corpus(f,io.BytesIO(ref_data))
assert source_check["sessions_verified"] == media_check["sessions_verified"] == prep["images"] == 10
assert audit["partitions"]["train"]["annotated_frames"] == 10
assert audit["partitions"]["train"]["negative_sessions"] == 6
for i in range(10):
    suffix = "jpg" if i < 4 else "png"
    a=cv2.imdecode(np.frombuffer((source/f"s{i:02d}.{suffix}").read_bytes(),np.uint8),cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    b=cv2.imdecode(np.frombuffer((prepared/"images"/f"frame_{i:012d}.png").read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    assert np.array_equal(a,b)
ref = root/"reference.jsonl"
ref.write_bytes(ref_data)
weights={"yolox-s":Path(os.environ["RUNNER_TEMP"])/"beerbb-yolox.onnx",
         "nanodet":Path(os.environ["RUNNER_TEMP"])/"beerbb-nanodet.onnx"}
outputs={}
records={}
results={}
for model,repeat in (("yolox-s",0),("nanodet",0),("nanodet",1),("yolox-s",1)):
    out=root/f"{model}-{repeat}.jsonl"
    args=[sys.executable,"-m","sanvic.predict_image_corpus","--model",model,"--weights",str(weights[model]),
          "--manifest",str(prepared/"manifest.jsonl"),"--media-index",str(prepared/"media-index.jsonl"),
          "--provenance",str(prepared/"provenance.jsonl"),"--annotations",str(ref),"--media-root",str(prepared),
          "--partition","train","--max-forwards","10","--predictions",str(out)]
    run=subprocess.run(args,check=True,capture_output=True,text=True,timeout=90)
    result=json.loads(run.stdout)
    assert result["frames_exported"]==10
    outputs[model,repeat]=out
    records[model,repeat]=[json.loads(row) for row in out.read_bytes().splitlines()[1:]]
    results[model,repeat]={"model":model,"repeat":repeat,"frames":result["frames_exported"],
        "environment":result["environment"],"model_sha256":result["detector"]["model_sha256"],
        "settings":result["detector"]["settings"],
        "load_cpu_seconds":result["load_cpu_seconds"],"load_wall_seconds":result["load_wall_seconds"],
        "detect_cpu_seconds":result["detect_and_normalize_cpu_seconds"],
        "detect_wall_seconds":result["detect_and_normalize_wall_seconds"],
        "peak_rss_after":result["peak_rss_after_bytes"]}
for model in weights:
    assert records[model,0]==records[model,1],"Repeat frame records differ"
comparisons=[]
for repeat in (0,1):
    with (prepared/"manifest.jsonl").open("rb") as f, ref.open("rb") as g, \
            outputs["yolox-s",repeat].open("rb") as left,outputs["nanodet",repeat].open("rb") as right:
        cmp=compare_class_projection(f,g,left,right,class_id=39,partition="train",seed=31,resamples=1000)
    p=cmp["projected_comparison"]
    assert p["admissions"]["both_present"]==10 and p["admissions"]["all_reference_frames_present_in_both"]
    assert p["statistics"]["group_count"]==5
    assert p["statistics"]["bootstrap"]["attempted"]==1000
    comparisons.append({"repeat":repeat,"both_present":p["admissions"]["both_present"],
        "baseline":p["statistics"]["baseline"],"candidate":p["statistics"]["candidate"],
        "baseline_empty":p["admissions"]["baseline_explicit_empty"],
        "candidate_empty":p["admissions"]["candidate_explicit_empty"],
        "bootstrap":p["statistics"]["bootstrap"],
        "negative_bottle_detections":{model:sum(
            sum(o["class_id"] == 39 and o["score"] >= .4 for o in row["objects"])
            for row in records[model,repeat] if row.get("kind") == "frame" and row["session_id"] >= "s04")
            for model in weights}})
assert comparisons[0]["baseline"]==comparisons[1]["baseline"]
assert comparisons[0]["candidate"]==comparisons[1]["candidate"]
print("BOTTLE_MIXED_DEV_RESULT",json.dumps({
    "scope":"mixed_provisional_class39_real_image_development_diagnostic_not_final_validation",
    "images":10,"reference_boxes":4,"negative_images":6,"source_groups":5,"pixel_parity":10,
    "source_bytes":prep["source_bytes"],"png_bytes":prep["png_bytes"],
    "total_forwards":40,"repeat_frame_records_equal":True,
    "processes":list(results.values()),"comparisons":comparisons,
    "human_second_review":False,"representative":False,"energy_measured":False,
    "published_media":0,"test_opened":False},sort_keys=True,allow_nan=False),flush=True)
