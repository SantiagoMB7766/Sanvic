"""Compare exact multiset fast path with the prior IoU graph; no model or media."""
from collections import Counter
import json
import math
import platform
import random
import statistics
import time

from sanvic.evaluation import _maximum_matching
from sanvic.object_evaluation import Box, ObjectBox, ObjectEvaluator, ObjectPrediction, box_iou
from sanvic.scalar_forecast import ScalarForecast


def old_counts(actual, detected, threshold):
    if actual == detected:
        return len(actual)
    adjacency = []
    for box in actual:
        eligible = [(score, j) for j, candidate in enumerate(detected)
                    if (score := box_iou(box, candidate)) >= threshold]
        adjacency.append([j for score, j in sorted(eligible, key=lambda x: (-x[0], x[1]))])
    return len(_maximum_matching(adjacency))


def current_counts(actual, detected, threshold):
    evaluator = ObjectEvaluator(min_iou=threshold)
    evaluator.update([ObjectBox(0, b) for b in actual],
                     [ObjectPrediction(ObjectBox(0, b), .9) for b in detected])
    return evaluator.summary()["micro"]["true_positives"]


def main():
    rng = random.Random(42)
    rows = []
    for n in (16, 64, 256, 500):
        actual = [Box(i / 1024, 0., (i + 1) / 1024, 1.) for i in range(n)]
        detected = actual.copy()
        rng.shuffle(detected)
        assert Counter(actual) == Counter(detected)
        times = {"graph": [], "multiset": []}
        for rep in range(7):
            order = ("graph", "multiset") if rep % 2 == 0 else ("multiset", "graph")
            for mode in order:
                start = time.process_time_ns()
                hits = (old_counts(actual, detected, .5) if mode == "graph"
                        else current_counts(actual, detected, .5))
                times[mode].append((time.process_time_ns() - start) / 1e6)
                assert hits == n
        rows.append({"n": n, "cpu_ms": times,
                     "median_cpu_ms": {k: statistics.median(v) for k, v in times.items()}})
    # Additional unequal multisets and threshold checks against the old graph.
    comparisons = 0
    pool = [Box(i / 16, 0., (i + 4) / 16, 1.) for i in range(12)]
    for _ in range(500):
        a = rng.choices(pool, k=rng.randrange(1, 17))
        b = a.copy() if rng.randrange(2) else rng.choices(pool, k=rng.randrange(1, 17))
        rng.shuffle(b)
        for threshold in (.25, .5, 1.):
            assert current_counts(a, b, threshold) == old_counts(a, b, threshold)
            comparisons += 1
    model = ScalarForecast()
    unit = math.ulp(0.)
    for i, value in enumerate((4, 6, 6, 8, 8, 9)):
        model.observe(i / 16, value * unit)
    result = model.predict(.1, max_std=0)
    assert result.prediction_std == unit and result.reason == "uncertain"
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "equivalent_counts": comparisons, "subnormal_std": result.prediction_std,
                      "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
