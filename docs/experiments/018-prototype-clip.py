"""Compare exact prototype implementations supplied as explicit local files."""
import importlib.util
import sys
import time
import statistics
import numpy as np


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: 018-prototype-clip.py BASELINE.py CANDIDATE.py")
    a_module, b_module = (load(name, path) for name, path in zip(
        ("baseline", "candidate"), sys.argv[1:]))
    rng = np.random.default_rng(42)
    a, b = a_module.ObjectPrototypes(384), b_module.ObjectPrototypes(384)
    for i in range(128):
        for _ in range(5):
            x = rng.normal(size=384)
            for model in (a, b):
                model.add(f"object_{i}", x)
    qs = rng.normal(size=(100, 384))
    for i, q in enumerate(qs):
        if i % 5 == 0:
            for model in (a, b):
                model.add(f"object_{i}", q)
        for threshold, margin in ((.8, .1), (-1, 0)):
            x, y = (m.predict(q, min_similarity=threshold, min_margin=margin)
                    for m in (a, b))
            assert (x.label, x.similarity, x.margin) == (y.label, y.similarity, y.margin)
    for model in (a, b):
        for q in qs[:10]:
            model.predict(q)
    runs = {"baseline": [], "candidate": []}
    for i in range(7):
        order = [("baseline", a), ("candidate", b)]
        if i % 2:
            order.reverse()
        for name, model in order:
            t = time.process_time()
            for q in qs:
                model.predict(q)
            runs[name].append((time.process_time() - t) * 10)
    print("200 results equal, 20 updates")
    print(runs)
    print({k: statistics.median(v) for k, v in runs.items()})


if __name__ == "__main__":
    main()
