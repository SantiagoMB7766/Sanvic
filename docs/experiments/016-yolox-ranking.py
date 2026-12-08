"""Isolate YOLOX score ranking; no model, validation, geometry or NMS timing.

Run from repository root: PYTHONPATH=. python docs/experiments/016-yolox-ranking.py
"""
import gc
import json
import platform
from statistics import median
from time import process_time_ns

import numpy as np
from sanvic.detection import _rank_candidates


def baseline(raw, threshold, top_k):
    classes = np.argmax(raw[:, 5:], axis=1)
    scores = raw[:, 4] * raw[np.arange(len(raw)), classes + 5]
    candidates = np.flatnonzero(scores >= threshold)
    order = np.argsort(-scores[candidates], kind="stable")[:top_k]
    candidates = candidates[order]
    return candidates, classes[candidates], scores[candidates]


def main():
    rng = np.random.default_rng(90)
    results = []
    for count in (0, 50, 840, 2100, 4199, 4200, 8400):
        raw = rng.random((8400, 85), dtype=np.float32)
        raw[:, 4] = 0.1
        raw[rng.choice(len(raw), count, replace=False), 4] = 0.9
        for a, b in zip(baseline(raw, 0.4, 300), _rank_candidates(raw, 0.4, 300)):
            np.testing.assert_array_equal(a, b)
        values = [[], []]
        for i in range(9):
            for k in ((0, 1) if i % 2 == 0 else (1, 0)):
                gc.collect()
                start = process_time_ns()
                for _ in range(30):
                    (baseline, _rank_candidates)[k](raw, 0.4, 300)
                values[k].append((process_time_ns() - start) / 30 / 1000)
        results.append(dict(eligible=count, baseline_us=values[0],
                            candidate_us=values[1], median_us=[median(v) for v in values]))
    print(json.dumps(dict(python=platform.python_version(), numpy=np.__version__,
                          platform=platform.platform(), results=results), indent=2))


if __name__ == "__main__":
    main()
