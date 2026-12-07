"""Paired synthetic NMS benchmark: python docs/experiments/013-nms.py OUTPUT.json."""

import gc
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc

import numpy as np
from sanvic import detection as current


BASE = "817b04d504ed19764f186a2bacfbbb7cd74b3176"


def baseline():
    raw = subprocess.check_output(["git", "show", f"{BASE}:sanvic/detection.py"])
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("sanvic._nms_base", loader=None))
    sys.modules[module.__name__] = module
    exec(compile(raw, f"{BASE}:sanvic/detection.py", "exec"), module.__dict__)
    return module, hashlib.sha256(raw).hexdigest()


def main():
    output = Path(sys.argv[1])
    if output.exists():
        raise FileExistsError(output)
    original, digest = baseline()
    result = {
        "baseline": BASE,
        "sha256": {"baseline": digest, "candidate": hashlib.sha256(Path(current.__file__).read_bytes()).hexdigest()},
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "numpy": np.__version__, "cpu_affinity": sorted(__import__("os").sched_getaffinity(0))},
        "method": "7 alternating paired trials, 20 calls per trial; preconstructed same inputs; CPU and wall, GC disabled during timer; separate Python tracemalloc 3 calls; no neural inference",
        "cases": {},
    }
    rng = np.random.default_rng(20261207)
    for label, count, classes in (("single_300", 300, 1), ("mixed_300", 300, 20),
                                  ("mixed_1000", 1000, 80), ("overlap_300", 300, 20)):
        origins = rng.integers(0, 400, size=(count, 2))
        sides = rng.integers(10, 90, size=(count, 2))
        if label == "overlap_300":
            origins %= 40
        boxes = np.column_stack((origins, origins + sides)).astype(np.float64)
        ids = rng.integers(0, classes, size=count)
        fn = {"baseline": original._nms, "candidate": current._nms}
        expected = fn["baseline"](boxes, ids, 100, .45)
        assert fn["candidate"](boxes, ids, 100, .45) == expected
        trials = []
        for rep in range(7):
            for key in (("baseline", "candidate") if rep % 2 == 0 else ("candidate", "baseline")):
                gc.collect()
                was_enabled = gc.isenabled()
                gc.disable()
                try:
                    start_cpu, start_wall = time.process_time(), time.perf_counter()
                    for _ in range(20):
                        fn[key](boxes, ids, 100, .45)
                    wall, cpu = time.perf_counter() - start_wall, time.process_time() - start_cpu
                finally:
                    if was_enabled:
                        gc.enable()
                trials.append({"repeat": rep + 1, "version": key, "cpu_s": cpu, "wall_s": wall})
        memory = {}
        for key in fn:
            gc.collect()
            tracemalloc.start()
            for _ in range(3):
                assert fn[key](boxes, ids, 100, .45) == expected
            memory[key] = dict(zip(("current_bytes", "peak_bytes"), tracemalloc.get_traced_memory()))
            tracemalloc.stop()
        result["cases"][label] = {"boxes": count, "classes": classes, "kept": len(expected),
                                  "trials": trials, "python_memory": memory,
                                  "cpu_median_s": {key: statistics.median(t["cpu_s"] for t in trials if t["version"] == key)
                                                   for key in fn}, "identical_indices": True}
    with output.open("x") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
