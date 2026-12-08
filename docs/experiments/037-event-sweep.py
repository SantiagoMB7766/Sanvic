"""Measure event graph construction on deterministic synthetic interval lists."""
import json
import platform
import random
import statistics
import time

from sanvic.evaluation import Interval, _direct_adjacency, _event_adjacency, _maximum_matching


def main():
    rng = random.Random(20261209)
    rows = []
    for n, dense in ((32, False), (100, False), (500, False), (1000, False),
                     (100, True), (500, True)):
        refs = [Interval(0, 2) if dense else Interval(i * 4, i * 4 + 2) for i in range(n)]
        preds = [Interval(1, 3) if dense else Interval(i * 4 + 1, i * 4 + 3) for i in range(n)]
        rng.shuffle(refs)
        rng.shuffle(preds)
        expected = _direct_adjacency(refs, preds, .3)
        timings = {"direct": [], "sweep": []}
        for rep in range(7):
            order = ("direct", "sweep") if rep % 2 == 0 else ("sweep", "direct")
            for mode in order:
                fn = _direct_adjacency if mode == "direct" else _event_adjacency
                start = time.process_time_ns()
                actual = fn(refs, preds, .3)
                timings[mode].append((time.process_time_ns() - start) / 1e6)
                assert actual == expected
        rows.append({"n": n, "dense": dense, "eligible": sum(map(len, expected)),
                     "cpu_ms": timings,
                     "median_cpu_ms": {k: statistics.median(v) for k, v in timings.items()}})
    cases = 0
    for _ in range(250):
        refs = [Interval(i * 4, i * 4 + rng.choice((1, 2, 8))) for i in range(70)]
        preds = [Interval(i * 4 + rng.choice((0, 1, 2)), i * 4 + 4) for i in range(70)]
        rng.shuffle(refs)
        rng.shuffle(preds)
        for threshold in (.1, .3, .5, 1.):
            old = _direct_adjacency(refs, preds, threshold)
            new = _event_adjacency(refs, preds, threshold)
            assert old == new
            assert list(_maximum_matching(old).items()) == list(_maximum_matching(new).items())
            cases += 1
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "equivalent_graphs_and_matching": cases, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
