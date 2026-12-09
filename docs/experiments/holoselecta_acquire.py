"""Acquire the explicitly separated HoloSelecta object-detection release.

No participant-study file, no combined archive, no model invocation, no test
opening and no publication. Only aggregate counts and public source metadata
are logged. No claims of COCO completeness, rights review or independence.
"""
import hashlib
import json
import re
import sys
import urllib.request
import urllib.error
import zipfile
import io
from collections import Counter
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, urlencode
from xml.etree import ElementTree
import cv2
import numpy as np

BASE = "https://data.mendeley.com/public-files/datasets/gz39ggf35n"
ALLOWED = {"data.mendeley.com","api.data.mendeley.com","drive.google.com","drive.usercontent.google.com","prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com","prod-dcd-datasets-public-files-eu-west-1.s3.amazonaws.com","prod-dcd-datasets-public-files-eu-west-1.s3-eu-west-1.amazonaws.com"}
ROOT = Path(sys.argv[1])
ROOT.mkdir(exist_ok=False)
MAX_ARCHIVE = 512*1024**2
MAX_EXPANDED = 768*1024**2
MAX_IMAGE = 16*1024**2
MAX_XML = 256*1024
MAX_META = 4*1024**2
def safe(url):
    p=urlsplit(url)
    return p.scheme=="https" and p.hostname in ALLOWED and p.port in (None,443) and p.username is None and p.password is None

class RestrictedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not safe(newurl):
            raise ValueError("unapproved_redirect_host")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

opener=urllib.request.build_opener(RestrictedRedirect())
def get(url,cap):
    if not safe(url):
        raise ValueError("unapproved_host")
    with opener.open(urllib.request.Request(url,headers={"User-Agent":"Sanvic public corpus research","Accept":"application/json, application/octet-stream, */*"}),timeout=30) as f:
        if not safe(f.geturl()):
            raise ValueError("unapproved_final_host")
        if f.headers.get("Content-Length") and int(f.headers["Content-Length"])>cap:
            raise ValueError("size_budget")
        data=f.read(cap+1)
    if len(data)>cap:
        raise ValueError("size_budget")
    return data

def list_metadata(kind,params):
    for base in (BASE,"https://api.data.mendeley.com/datasets/publics/gz39ggf35n"):
        try:
            raw=get(base+"/"+kind+"?"+urlencode({"version":1,**params}),MAX_META)
            obj=json.loads(raw)
            if isinstance(obj,dict):
                obj=obj.get(kind,obj.get("data",obj.get("items")))
            if not isinstance(obj,list) or any(not isinstance(x,dict) for x in obj):
                raise ValueError("unexpected_metadata")
            return obj
        except (OSError,ValueError) as e:
            print("METADATA_ATTEMPT",kind,type(e).__name__,getattr(e,"code",None),flush=True)
    return []

def name(e):
    return str(e.get("filename",e.get("name","")))[:200]
def detection_name(s):
    s=re.sub(r"[^a-z0-9]","",s.lower())
    return any(k in s for k in ("objectdetection","detectiondata","boundingbox","pascalvoc","labelimg","labelledimages","labeledimages","annotatedimages","imageannotation","imagelabel"))
def sensitive_name(s):
    s=s.lower()
    return any(k in s for k in ("participant","survey","questionnaire","userstudy","user study","interview","demograph","personal","experiment","intervention","consumer","respondent","mixed reality","headset"))
def entry_size(e):
    d=e.get("content_details") or {}
    return int(d.get("size",e.get("size",0)) or 0)
def public_summary(entries):
    return [{"name":name(x),"size":entry_size(x)} for x in entries if not sensitive_name(name(x))][:100]

files=list_metadata("files",{"folder_id":"root"})
folders=list_metadata("folders",{})
print("ROOT_FILES",json.dumps(public_summary(files)),flush=True)
print("ROOT_FOLDERS",json.dumps([name(x) for x in folders if not sensitive_name(name(x))][:100]),flush=True)
# Only explicitly detection-specific folders can be descended. No generic
# download-all, participant studies or ambiguous combined data.
eligible=[]
for e in files:
    if detection_name(name(e)) and not sensitive_name(name(e)):
        eligible.append(e)
for folder in folders[:100]:
    if not detection_name(name(folder)) or sensitive_name(name(folder)):
        continue
    fid=folder.get("id")
    if not isinstance(fid,str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}",fid):
        continue
    fs=list_metadata("files",{"folder_id":fid})
    print("DETECTION_FOLDER",json.dumps({"name":name(folder),"files":public_summary(fs)}),flush=True)
    eligible.extend(e for e in fs if not sensitive_name(name(e)))
archives=[e for e in eligible if name(e).lower().endswith(".zip") and 0<entry_size(e)<=MAX_ARCHIVE]
result={"eligible_archives":len(archives),"acquired":False,"images":0,"boxes":0,
        "human_review_sanvic":False,"coco_mapping":False,"representative":False,"test_opened":False,"inference":0}
if len(archives)==1:
    e=archives[0]
    details=e.get("content_details") or {}
    url=details.get("download_url")
    expected=details.get("sha256_hash")
    if not isinstance(url,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-fA-F0-9]{64}",expected):
        result["blocker"]="missing_verifiable_download_or_digest"
        print("HOLOSELECTA_RESULT",json.dumps(result,sort_keys=True),flush=True)
        sys.exit(0)
    try:
        raw=get(url,entry_size(e))
    except (OSError,ValueError) as exc:
        result["blocker"]="download_failed_"+type(exc).__name__
        print("HOLOSELECTA_RESULT",json.dumps(result,sort_keys=True),flush=True)
        sys.exit(0)
    assert len(raw)==entry_size(e) and hashlib.sha256(raw).hexdigest()==expected.lower()
    result.update(acquired=True,archive_bytes=len(raw),archive_sha256=expected.lower(),source="mendeley_v1",provider_digest_verified=True)
else:
    # Original authors' separate product-detection release, linked in the
    # README of tobiagru/ObjectDetectionGroceryProducts at a7761f1.
    # Do not download the combined Mendeley record. Require attachment
    # metadata identifying the specific product-image release before reading.
    url="https://drive.usercontent.google.com/download?id=1OofnsREqF1QNfUqZPZgcXu2VkWr2JUMA&export=download&confirm=t"
    try:
        with opener.open(urllib.request.Request(url,headers={"User-Agent":"Sanvic public corpus research"}),timeout=30) as f:
            if not safe(f.geturl()):
                raise ValueError("unapproved_final_host")
            from email.message import Message
            headers=Message()
            headers["Content-Disposition"]=f.headers.get("Content-Disposition","")
            attachment=headers.get_filename() or ""
            ct=f.headers.get_content_type()
            print("AUTHOR_ATTACHMENT",json.dumps({"name":attachment[:160],"type":ct,"content_length":f.headers.get("Content-Length")}),flush=True)
            if not attachment.lower().endswith(".zip") or sensitive_name(attachment) or not ("holoselecta" in attachment.lower() or detection_name(attachment)):
                raise ValueError("not_explicit_detection_attachment")
            if ct not in ("application/zip","application/x-zip-compressed","application/octet-stream"):
                raise ValueError("unexpected_attachment_type")
            size=f.headers.get("Content-Length")
            if size and int(size)>MAX_ARCHIVE:
                raise ValueError("size_budget")
            raw=f.read(MAX_ARCHIVE+1)
            if len(raw)>MAX_ARCHIVE or (size and len(raw)!=int(size)) or not raw.startswith(b"PK"):
                raise ValueError("incomplete_or_non_zip")
        result.update(acquired=True,archive_bytes=len(raw),archive_sha256=hashlib.sha256(raw).hexdigest(),
                      source="author_detection_link",provider_digest_verified=False)
    except (OSError,ValueError) as exc:
        result["blocker"]="author_attachment_failed_"+type(exc).__name__
        result["http_status"]=getattr(exc,"code",None)
        print("HOLOSELECTA_RESULT",json.dumps(result,sort_keys=True),flush=True)
        sys.exit(0)
with zipfile.ZipFile(io.BytesIO(raw)) as z:
    info=z.infolist()
    assert len(info)<=4000 and sum(i.file_size for i in info)<=MAX_EXPANDED
    assert len({i.filename for i in info})==len(info)
    for i in info:
        p=PurePosixPath(i.filename)
        assert not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename
        assert not i.flag_bits & 1 and not sensitive_name(i.filename)
    # No extraction of arbitrary archive entries; use known image/XML only.
    imgs={i.filename:i for i in info if PurePosixPath(i.filename).suffix.lower() in (".jpg",".jpeg",".png") and 0<i.file_size<=MAX_IMAGE}
    xmls={i.filename:i for i in info if PurePosixPath(i.filename).suffix.lower()==".xml" and 0<i.file_size<=MAX_XML}
    index={}
    dup=set()
    for path in imgs:
        stem=PurePosixPath(path).stem
        if stem in index:dup.add(stem)
        index[stem]=path
    xindex={}
    for path in xmls:
        stem=PurePosixPath(path).stem
        if stem in xindex:dup.add(stem)
        xindex[stem]=path
    common=sorted(set(index)&set(xindex)-dup)
    result["pairs_available"]=len(common)
    # Parse all paired labels before touching pixels; no label IDs printed.
    counts=Counter()
    classes=set()
    day_groups=Counter()
    seen=set()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    # Inspect at most 48 deterministic original pairs, prioritizing different
    # apparent capture days; timestamps are only a weak grouping proxy.
    days={}
    for stem in common:
        m=re.search(r"(20[0-9]{6})",stem)
        day=m.group(1) if m else "unknown"
        days.setdefault(day,[]).append(stem)
    def key(s):return hashlib.sha256(("sanvic-holoselecta-dev-r1:"+s).encode()).hexdigest()
    pools=[sorted(v,key=key) for _,v in sorted(days.items())]
    sample=[]
    for i in range(48):
        for pool in pools:
            if i<len(pool) and len(sample)<48:sample.append(pool[i])
    for stem in sample:
        counts["attempted"]+=1
        xb=z.read(xindex[stem]);ib=z.read(index[stem])
        if b"<!DOCTYPE" in xb.upper() or b"<!ENTITY" in xb.upper():
            counts["xml_reject"]+=1;continue
        try:
            n=ElementTree.fromstring(xb)
            if n.tag!="annotation":raise ValueError
            w,h=int(n.findtext("size/width")),int(n.findtext("size/height"))
            if not(0<w<=10000 and 0<h<=10000 and w*h<=20_000_000):raise ValueError
            boxes=[]
            for obj in n.findall("object"):
                label=obj.findtext("name") or ""
                if not re.fullmatch(r"[0-9]{8,14}",label):raise ValueError
                x1,y1,x2,y2=[int(obj.findtext("bndbox/"+k)) for k in ("xmin","ymin","xmax","ymax")]
                if not(0<=x1<x2<=w and 0<=y1<y2<=h):raise ValueError
                boxes.append((label,x1,y1,x2,y2))
            if not boxes or len(boxes)!=len(set(boxes)):raise ValueError
        except (TypeError,ValueError,ElementTree.ParseError):
            counts["xml_reject"]+=1;continue
        try:
            a=cv2.imdecode(np.frombuffer(ib,np.uint8),cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION)
            b=cv2.imdecode(np.frombuffer(ib,np.uint8),cv2.IMREAD_COLOR)
            if a is None or b is None:raise ValueError
        except (cv2.error,ValueError):
            counts["decode_reject"]+=1;continue
        if a.shape[:2]!=(h,w) or a.shape!=b.shape or not np.array_equal(a,b):
            counts["orientation_or_dimensions_reject"]+=1;continue
        digest=hashlib.sha256(a.tobytes()).hexdigest()
        if digest in seen:
            counts["duplicate"]+=1;continue
        seen.add(digest)
        m=re.search(r"(20[0-9]{6})",stem)
        day_groups[m.group(1) if m else "unknown"]+=1
        classes.update(t[0] for t in boxes)
        counts["candidate"]+=1
        counts["boxes"]+=len(boxes)
        counts["boxes_below_0_1_percent"]+=sum((t[3]-t[1])*(t[4]-t[2])<w*h*.001 for t in boxes)
    result.update(counts=dict(counts),images=counts["candidate"],boxes=counts["boxes"],
       capture_day_proxies=len(day_groups),conservative_source_groups=1,
       gtin_classes=len(classes),scope="product_GTIN_not_COCO",negatives_verified=0)
print("HOLOSELECTA_RESULT",json.dumps(result,sort_keys=True),flush=True)
