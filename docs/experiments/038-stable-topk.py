"""Compare exact stable detector ranking on identical finite score vectors."""
import json
import platform
import statistics
import time

import numpy as np

from sanvic.detection import _stable_top_k


def direct(scores, indices, k):
    return indices[np.argsort(-scores[indices], kind="stable")[:k]]


def main():
    rng = np.random.default_rng(20261209)
    rows = []
    comparisons = 0
    for n in (100, 3549, 8400):
        for kind in ("random", "ties", "equal"):
            for k in (50, 300, 1000):
                scores = np.asarray(
                    rng.random(n) if kind == "random" else
                    rng.integers(0, 8, n) / 8 if kind == "ties" else np.full(n, .5),
                    dtype=np.float32,
                )
                indices = np.arange(n)
                expected = direct(scores, indices, k)
                np.testing.assert_array_equal(_stable_top_k(scores, indices, k), expected)
                times = {"sort": [], "partial": []}
                for rep in range(7):
                    order = ("sort", "partial") if rep % 2 == 0 else ("partial", "sort")
                    for mode in order:
                        fn = direct if mode == "sort" else _stable_top_k
                        start = time.process_time_ns()
                        for _ in range(100):
                            result = fn(scores, indices, k)
                        times[mode].append((time.process_time_ns() - start) / 100 / 1e6)
                        np.testing.assert_array_equal(result, expected)
                rows.append({"n": n, "kind": kind, "k": k,
                             "median_cpu_ms": {key: statistics.median(v) for key, v in times.items()}})
    for _ in range(1000):
        n = int(rng.integers(1, 8401))
        k = int(rng.integers(1, 1001))
        scores = rng.integers(0, 128, n).astype(np.float32) / 128
        indices = np.flatnonzero(scores >= .4)
        np.testing.assert_array_equal(_stable_top_k(scores, indices, k), direct(scores, indices, k))
        comparisons += 1
    print(json.dumps({"platform": platform.platform(), "numpy": np.__version__,
                      "equivalent_rankings": comparisons, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
