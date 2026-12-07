"""Offline paired benchmark; run from repo root with its locked Python environment.

python docs/experiments/012-spatial-iou.py BASE_COMMIT OUTPUT_NEW.json
Inputs are geometric controls, not evidence of detector quality.
"""

import gc
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc

from sanvic import object_evaluation as candidate


def load_baseline(commit):
    source = subprocess.check_output(
        ["git", "show", f"{commit}:sanvic/object_evaluation.py"]
    )
    name = "sanvic._iou_baseline"
    spec = importlib.util.spec_from_loader(name, loader=None)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(source, f"{commit}:object_evaluation.py", "exec"), module.__dict__)
    return module, hashlib.sha256(source).hexdigest()


def inputs(module, case):
    n = 128 if case == "dense" else 256
    boxes = [
        (.01 + (i % 16) * .025, .01 + (i // 16) * .025,
         .02 + (i % 16) * .025, .02 + (i // 16) * .025)
        for i in range(n)
    ]
    if case == "dense":
        boxes = [(.1, .1, .9, .9)] * n
    predicted = boxes
    if case in ("disjoint_x", "disjoint_y"):
        dx, dy = (.55, 0) if case == "disjoint_x" else (0, .55)
        predicted = [(x1 + dx, y1 + dy, x2 + dx, y2 + dy)
                     for x1, y1, x2, y2 in boxes]
    refs = [module.ObjectBox(0, module.Box(*box)) for box in boxes]
    preds = [module.ObjectPrediction(module.ObjectBox(0, module.Box(*box)),
                                     .1 if case == "filtered" else .9)
             for box in predicted]
    return refs, [] if case == "missing" else preds


def run():
    commit, output = sys.argv[1:]
    if Path(output).exists():
        raise FileExistsError(output)
    baseline, baseline_hash = load_baseline(commit)
    result = {
        "baseline_commit": commit,
        "module_sha256": {"baseline": baseline_hash, "candidate": hashlib.sha256(
            Path(candidate.__file__).read_bytes()).hexdigest()},
        "environment": {"python": platform.python_version(),
                        "platform": platform.platform(), "cpu": platform.processor(),
                        "logical_cpus": os.cpu_count(),
                        "cpu_model": next((line.split(":", 1)[1].strip()
                            for line in Path("/proc/cpuinfo").read_text().splitlines()
                            if line.startswith("model name")), "unknown")
                            if Path("/proc/cpuinfo").exists() else "unavailable",
                        "packages": {p: importlib.metadata.version(p)
                                     for p in ("numpy", "opencv-python")}},
        "method": {"repeats": 7, "order": "alternating AB/BA",
                   "updates_per_trial": 10, "warmup_updates": 1,
                   "timing": "update only; construction, summary, GC excluded",
                   "memory": "separate three-update tracemalloc; Python only, not RSS",
                   "data": "synthetic normalized boxes; one class; score=.4, IoU=.5",
                   "hardware_scope": "same process and hardware, no neural inference"},
        "cases": {},
    }
    for case in ("disjoint_x", "disjoint_y", "sparse", "dense", "missing", "filtered"):
        modules = {"baseline": baseline, "candidate": candidate}
        data = {key: inputs(mod, case) for key, mod in modules.items()}
        # Compare every matrix value exactly, separately from timing.
        ra, pa = data["baseline"]
        rb, pb = data["candidate"]
        assert all(baseline.box_iou(a.box, b.object.box) ==
                   candidate.box_iou(c.box, d.object.box)
                   for a, c in zip(ra, rb) for b, d in zip(pa, pb))
        for key, mod in modules.items():
            mod.ObjectEvaluator().update(*data[key])
        trials, summaries, memory = [], {}, {}
        for repeat in range(7):
            for key in (("baseline", "candidate") if repeat % 2 == 0
                        else ("candidate", "baseline")):
                evaluator = modules[key].ObjectEvaluator()
                gc.collect()
                cpu, wall = time.process_time(), time.perf_counter()
                for _ in range(10):
                    evaluator.update(*data[key])
                trials.append({"repeat": repeat + 1, "version": key,
                               "wall_seconds": time.perf_counter() - wall,
                               "cpu_seconds": time.process_time() - cpu})
                summaries[key] = evaluator.summary()
        assert summaries["baseline"] == summaries["candidate"]
        for key, mod in modules.items():
            evaluator = mod.ObjectEvaluator()
            gc.collect()
            tracemalloc.start()
            for _ in range(3):
                evaluator.update(*data[key])
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            memory[key] = {"current_bytes": current, "peak_bytes": peak}
        timing = {key: {metric: {"median": statistics.median(values),
                                "min": min(values), "max": max(values)}
                        for metric in ("cpu_seconds", "wall_seconds")
                        if (values := [t[metric] for t in trials if t["version"] == key])}
                  for key in modules}
        result["cases"][case] = {"reference_boxes": len(ra), "predicted_boxes": len(pa),
                                 "timing": timing, "trials": trials,
                                 "python_memory": memory,
                                 "identical_iou_and_summaries": True,
                                 "summary": summaries["baseline"]}
    with Path(output).open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    run()
