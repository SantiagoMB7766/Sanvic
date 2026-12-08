"""Compare a supplied historical ScalarForecast with the checked-out module.

Run from the repository root with PYTHONPATH=.; no data, weights or network.
The baseline is trusted local Python code explicitly selected by the operator.
"""

import argparse
from collections import Counter
from decimal import Decimal, localcontext
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import random
import statistics
import sys
import time
import tracemalloc

from sanvic.scalar_forecast import ScalarForecast


def reference(points, horizon):
    # Independent batch calculation on the actual binary float inputs.
    with localcontext() as ctx:
        ctx.prec = 90
        data = [(Decimal(t), Decimal(y)) for t, y in points]
        n = len(data)
        mt = sum(t for t, _ in data) / n
        my = sum(y for _, y in data) / n
        xx = sum((t - mt)**2 for t, _ in data)
        slope = sum((t - mt) * (y - my) for t, y in data) / xx
        offset = data[-1][0] + Decimal(horizon) - mt
        sse = sum((y - my - slope * (t - mt))**2 for t, y in data)
        std = (sse / (n - 2) * (1 + Decimal(1)/n + offset**2/xx)).sqrt()
        return float(my + slope * offset), float(slope), float(std)


def cases():
    rng = random.Random(20261208)
    datasets = {}
    for name, scale, noise in [
        ("ordinary_noise", 1.0, 0.02),
        ("near_line", 1.0, 1e-10),
        ("tiny_signal", 1e-200, 0.02),
    ]:
        segments = []
        for _ in range(40):
            origin = rng.uniform(0.25, 0.4)
            slope = rng.uniform(0.05, 0.15)
            segments.append([(i/16, scale * (origin + slope * (i/16)
                              + rng.uniform(-noise, noise))) for i in range(32)])
        datasets[name] = segments
    return datasets


def quality(factory, segments):
    counts = Counter()
    max_value_error = max_slope_error = max_std_error = 0.0
    for points in segments:
        model = factory()
        for i, (t, y) in enumerate(points):
            model.observe(t, y)
            if i < 2:
                continue
            value, slope, std = reference(points[:i+1], 0.2)
            result = model.predict(0.2, max_std=1)
            counts[result.reason] += 1
            if result.value is not None:
                max_value_error = max(max_value_error, abs(result.value - value))
                max_slope_error = max(max_slope_error, abs(result.slope - slope))
                max_std_error = max(max_std_error, abs(result.prediction_std - std))
                if result.prediction_std == 0 and std > 0:
                    counts["zero_std_with_nonzero_reference"] += 1
            # Deliberately strict query: must reject at half the oracle std.
            # These synthetic numerical decisions are not event FP/FN rates.
            if model.predict(0.2, max_std=std / 2).value is not None:
                counts["accepted_below_reference_uncertainty"] += 1
    return {
        "queries": sum(len(s) - 2 for s in segments),
        "counts": dict(counts),
        "max_abs_value_error": max_value_error,
        "max_abs_slope_error": max_slope_error,
        "max_abs_std_error": max_std_error,
    }


def workload(factory, segments, loops):
    accepted = 0
    for _ in range(loops):
        for points in segments:
            model = factory()
            for t, y in points:
                model.observe(t, y)
                accepted += model.predict(0.2).value is not None
    return accepted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("forecast_baseline", args.baseline)
    baseline = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = baseline
    spec.loader.exec_module(baseline)
    factories = {"baseline": baseline.ScalarForecast, "candidate": ScalarForecast}
    datasets = cases()
    quality_results = {
        name: {variant: quality(factory, segments) for variant, factory in factories.items()}
        for name, segments in datasets.items()
    }
    # Timing uses ordinary noisy data; correctness covers all three scales.
    # Inputs are constructed once; repeats alternate variant order.
    segments = datasets["ordinary_noise"]
    repetitions, loops = 9, 20
    timings = {name: {"cpu_ms": [], "wall_ms": []} for name in factories}
    for factory in factories.values():
        workload(factory, segments, 2)
    for repeat in range(repetitions):
        order = list(factories)
        if repeat % 2:
            order.reverse()
        for name in order:
            cpu, wall = time.process_time(), time.perf_counter()
            workload(factories[name], segments, loops)
            timings[name]["wall_ms"].append((time.perf_counter() - wall) * 1000)
            timings[name]["cpu_ms"].append((time.process_time() - cpu) * 1000)
    memory = {}
    for name, factory in factories.items():
        tracemalloc.start()
        workload(factory, segments, loops)
        memory[name] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    import sanvic.scalar_forecast as candidate
    cpu_model = "unknown"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        cpu_model = next((line.split(":", 1)[1].strip()
                          for line in cpuinfo.read_text().splitlines()
                          if line.startswith("model name")), "unknown")
    result = {
        "scope": "synthetic_scalar_numerics_not_neural_accuracy",
        "python": platform.python_version(),
        "system": platform.system(), "machine": platform.machine(), "cpu": cpu_model,
        "baseline_sha256": hashlib.sha256(args.baseline.read_bytes()).hexdigest(),
        "candidate_sha256": hashlib.sha256(Path(candidate.__file__).read_bytes()).hexdigest(),
        "quality": quality_results,
        "timing": {
            "scope": "construction_observe_predict_no_history_retained",
            "queries_per_repeat": sum(map(len, segments)) * loops,
            "repetitions": repetitions,
            "alternated_order": True,
            "measurements": timings,
            "median_cpu_ms": {name: statistics.median(v["cpu_ms"])
                              for name, v in timings.items()},
        },
        "tracemalloc_peak_bytes": memory,
        "limitations": ["not_RSS", "not_energy", "not_real_world_uncertainty",
                        "single_process_same_hardware_alternated_not_isolated_neural_benchmark"],
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
