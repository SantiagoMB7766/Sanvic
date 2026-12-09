"""Real approved model startup lifecycle check, synthetic inputs only."""
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from sanvic import detection, nanodet

root=Path(sys.argv[1]).resolve()
weights={"yolox-s":root/"yolo.onnx","nanodet":root/"nano.onnx"}
modules={"yolox-s":detection,"nanodet":nanodet}
for name,p in weights.items():
    mod=modules[name]
    assert p.stat().st_size==mod.MODEL_SIZE_BYTES
    with p.open("rb") as stream:
        assert hashlib.file_digest(stream,"sha256").hexdigest()==mod.MODEL_SHA256

env=os.environ.copy()
env["SANVIC_TEST_MODEL"]=str(weights["yolox-s"])
env["SANVIC_TEST_NANODET"]=str(weights["nanodet"])
focal=subprocess.run([sys.executable,"-m","pytest","-q","tests/test_detection.py","tests/test_nanodet.py"],env=env,capture_output=True,text=True,timeout=240)
print(focal.stdout,flush=True)
if focal.returncode or " skipped" in focal.stdout:
    raise RuntimeError("real-model regression suite did not fully pass")
results={}
def run(label, model=None, path=None, error=None):
    report=root/(label+".json")
    export=root/(label+".jsonl")
    args=[sys.executable,"-m","sanvic.cli","--source","synthetic_stop_sign",
          "--seconds","3","--report",str(report)]
    if model is not None:
        if model=="nanodet":
            args+=["--detector",model]
        args+=["--model",str(path),"--objects-jsonl",str(export),"--session-id","lifecycle"]
    proc=subprocess.run(args,capture_output=True,text=True,timeout=90)
    if error is not None:
        assert proc.returncode==1, (label,proc.returncode)
        assert error in proc.stderr, label
        assert not report.exists() and not export.exists(), label
        assert not proc.stdout.strip(), label
        results[label]={"exit":1,"no_publication":True,"expected_failure":error}
        return None
    if proc.returncode:
        # CLI input paths are generated locally; no private data or credentials.
        raise RuntimeError(label+": "+proc.stderr[-1000:])
    summary=json.loads(proc.stdout)
    assert summary==json.loads(report.read_text(encoding="utf-8"))
    obj=summary["object_detection"]
    if model is None:
        assert obj=={"enabled":False}
        assert summary["object_export"]=={"enabled":False,"records":0}
        assert summary["inference_policy"]=={"kind":"disabled"}
        assert not export.exists()
        results[label]={"exit":0,"detector_enabled":False,"source":summary["source_kind"]}
        return None
    assert obj["enabled"] and obj["model_sha256"]==modules[model].MODEL_SHA256
    assert obj["frames_inferred"]>0
    rows=[json.loads(line) for line in export.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["kind"]=="manifest" and rows[-1]["kind"]=="end"
    frames=rows[1:-1]
    assert len(frames)==obj["frames_inferred"]==summary["object_export"]["records"]
    assert all(x["kind"]=="frame" for x in frames)
    payload=json.dumps(rows[1:],sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    results[label]={"exit":0,"frames_inferred":obj["frames_inferred"],"model_sha256":obj["model_sha256"],
        "frame_end_sha256":hashlib.sha256(payload).hexdigest(),"cpu_seconds":summary["cpu_seconds"],
        "wall_seconds":summary["wall_seconds"],"peak_rss_bytes":summary["resources"]["process_peak_rss_bytes"],
        "environment":summary["environment"]}
    return payload

baseline={name:run("baseline_"+name,name,p) for name,p in weights.items()}
# A deliberately wrong approved export must not be silently selected.
run("wrong_yolo","yolox-s",weights["nanodet"],"Model size/SHA-256 mismatch")
run("wrong_nano","nanodet",weights["yolox-s"],"Model size/SHA-256 mismatch")
for name,p in weights.items():
    backup=p.with_suffix(".approved")
    p.rename(backup)
    try:
        run("withdrawn_"+name,name,p,"Expected an existing local ONNX model file")
        data=bytearray(backup.read_bytes())
        data[len(data)//2]^=1
        p.write_bytes(data)
        del data
        assert p.stat().st_size==modules[name].MODEL_SIZE_BYTES
        run("corrupt_"+name,name,p,"Model size/SHA-256 mismatch")
    finally:
        p.unlink(missing_ok=True)
        backup.rename(p)
    assert run("restored_"+name,name,p)==baseline[name], name
# Disabled mode is explicitly selected; never treated as equivalent detector.
run("degraded_no_detector")
# Final default startup after explicit switch/withdrawal restores identical rows.
assert run("rollback_default","yolox-s",weights["yolox-s"])==baseline["yolox-s"]
assert len(results)==12
print("MODEL_LIFECYCLE_RESULT",json.dumps({"os":platform.system(),"python":platform.python_version(),
    "checks":results,"cases":len(results),"focal_tests_passed":True,
    "hot_update_tested":False,"physical_camera":False,"representative":False,
    "pilot":False,"model_bytes_published":0},sort_keys=True,allow_nan=False),flush=True)
