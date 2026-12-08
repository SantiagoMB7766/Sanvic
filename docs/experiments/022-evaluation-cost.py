"""Paired isolated benchmark of evaluation, not detector accuracy or RSS."""
import json
import math
from fractions import Fraction
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import time
import tracemalloc
import types

from sanvic import compare_objects as comparison
from sanvic import object_evaluation as objects

BASE = "266b1f1936cd0386d26bf8c99d9d62bae35ee970"
PRIOR = "f578ad921213d8e8b752fa2e11af5c80d4f5296d"


def previous_module(path, name, revision=BASE):
    source = subprocess.check_output(["git", "show", f"{revision}:{path}"], text=True)
    module = types.ModuleType("sanvic." + name)
    sys.modules[module.__name__] = module
    exec(compile(source, revision + ":" + path, "exec"), module.__dict__)
    return module


def session(classes, variant):
    counts = {str(i): objects.Counts(i % 3 + variant, i % 2, 4 - i % 3 - variant)
              for i in range(classes)}
    micro = objects.Counts()
    for c in counts.values():
        micro += c
    return {"frames_evaluated": 10, "aligned_prediction_frames": 8 + variant,
            "missing_prediction_frames": 2 - variant, "micro": micro.as_dict(),
            "per_class": {k: v.as_dict() for k, v in counts.items()}}


def paired(baseline, candidate, calls, repeats=7):
    runs = {"baseline": [], "candidate": []}
    peaks = {"baseline": [], "candidate": []}
    for rep in range(repeats):
        order = [("baseline", baseline), ("candidate", candidate)]
        if rep % 2:
            order.reverse()
        for name, run in order:
            run()
            start = time.process_time_ns()
            for _ in range(calls):
                run()
            runs[name].append((time.process_time_ns() - start) / calls)
            tracemalloc.start()
            run()
            peaks[name].append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
    return {"calls_per_repetition": calls, "repetitions": repeats,
            "cpu_ns_per_call": runs, "tracemalloc_peak_bytes": peaks,
            "medians": {k: {"cpu_ns": statistics.median(runs[k]),
                            "tracemalloc_peak_bytes": statistics.median(peaks[k])} for k in runs}}


def main():
    baseline_iou = previous_module("sanvic/object_evaluation.py", "_old_objects").box_iou
    baseline_compare = previous_module("sanvic/compare_objects.py", "_old_compare")._compare_rows
    prior_iou = previous_module("sanvic/object_evaluation.py", "_prior_objects", PRIOR).box_iou
    candidate_iou = objects.box_iou
    candidate_compare = comparison._compare_rows
    check_reference_support = comparison._check_reference_support
    Box = objects.Box
    rng = random.Random(20261208)
    pairs = []
    for _ in range(1000):
        x, y = rng.randrange(100) / 200, rng.randrange(100) / 200
        a = Box(x, y, x + .2, y + .2)
        dx, dy = rng.randrange(-20, 70) / 200, rng.randrange(-20, 70) / 200
        b = Box(max(0., x + dx), max(0., y + dy),
                min(1., x + .3 + dx), min(1., y + .3 + dy))
        pairs.append((a, b))
    assert all(baseline_iou(a, b) == prior_iou(a, b) == candidate_iou(a, b) for a, b in pairs)
    extremes = []
    for size in (1e-150, 1e-160, 1e-170, 1e-200, 1e-300, math.ulp(0.0) * 4):
        a, b = Box(0., 0., 1., size), Box(0., 0., size, 1.)
        q = Fraction(size)
        expected = float(q / (2 - q))
        old, new = baseline_iou(a, b), candidate_iou(a, b)
        assert math.isclose(new, expected, rel_tol=2e-15, abs_tol=0.)
        assert new == candidate_iou(b, a) == prior_iou(a, b)
        extremes.append({"size": size, "expected": expected, "baseline": old, "candidate": new})
    ordinary = paired(lambda: [baseline_iou(*p) for p in pairs],
                      lambda: [candidate_iou(*p) for p in pairs], 100)
    extreme_pairs = [(Box(0., 0., 1., 1e-200), Box(0., 0., 1e-200, 1.))] * 1000
    extreme_cost = paired(lambda: [baseline_iou(*p) for p in extreme_pairs],
                          lambda: [candidate_iou(*p) for p in extreme_pairs], 100)
    results = {}
    for n in (1, 16, 80):
        a, b = session(n, 0), session(n, 1)
        assert baseline_compare(a, b) == candidate_compare(a, b)
        check_reference_support(a, b)
        results[str(n)] = {"summary_only": paired(lambda: baseline_compare(a, b),
                                                     lambda: check_reference_support(a, b), 500),
                           "session_output": paired(lambda: baseline_compare(a, b),
                                                      lambda: candidate_compare(a, b), 500)}
    refined_ordinary = paired(lambda: [prior_iou(*p) for p in pairs],
                              lambda: [candidate_iou(*p) for p in pairs], 100)
    refined_extreme = paired(lambda: [prior_iou(*p) for p in extreme_pairs],
                             lambda: [candidate_iou(*p) for p in extreme_pairs], 100)
    cpuinfo = Path("/proc/cpuinfo")
    cpu = next((x.split(":", 1)[1].strip() for x in cpuinfo.read_text().splitlines()
                if x.startswith("model name")), "unknown") if cpuinfo.is_file() else "unknown"
    print(json.dumps({"python": platform.python_version(), "platform": platform.platform(),
                      "cpu": cpu, "ordinary_iou_pairs": len(pairs),
                      "ordinary_iou_identical": True, "ordinary_iou_batch": ordinary,
                      "extreme_iou": extremes, "extreme_iou_batch": extreme_cost,
                      "refinement_ordinary": refined_ordinary, "refinement_extreme": refined_extreme,
                      "validated_row_comparison": results}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
