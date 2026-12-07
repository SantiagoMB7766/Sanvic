"""Compare exact support counting loops, not full audit or model inference."""

import argparse
import gc
import random
from statistics import median
from time import process_time_ns


def baseline(frames):
    per_class = {}
    observed_classes = set()
    for frame in frames:
        frame_classes = set()
        for class_id in frame:
            support = per_class.setdefault(
                str(class_id), {"instances": 0, "frames": 0, "sessions": 0}
            )
            support["instances"] += 1
            frame_classes.add(class_id)
        for class_id in frame_classes:
            per_class[str(class_id)]["frames"] += 1
        observed_classes.update(frame_classes)
    for class_id in observed_classes:
        per_class[str(class_id)]["sessions"] += 1
    return per_class


def candidate(frames):
    per_class = {}
    observed_classes = set()
    for frame in frames:
        frame_classes = set()
        for class_id in frame:
            key = str(class_id)
            support = per_class.get(key)
            if support is None:
                support = per_class[key] = {"instances": 0, "frames": 0, "sessions": 0}
            support["instances"] += 1
            frame_classes.add(class_id)
        for class_id in frame_classes:
            per_class[str(class_id)]["frames"] += 1
        observed_classes.update(frame_classes)
    for class_id in observed_classes:
        per_class[str(class_id)]["sessions"] += 1
    return per_class


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=12)
    args = parser.parse_args()
    if not 4 <= args.rounds <= 40:
        parser.error("rounds must be in [4,40]")
    rng = random.Random(80)
    for classes, boxes in ((1, 1), (1, 500), (80, 500), (80, 0)):
        frames = [tuple(rng.randrange(classes) for _ in range(boxes)) for _ in range(500)]
        expected = baseline(frames)
        assert candidate(frames) == expected
        results = [[], []]
        for i in range(args.rounds):
            for k in (0, 1) if i % 2 == 0 else (1, 0):
                gc.collect()
                start = process_time_ns()
                actual = (baseline, candidate)[k](frames)
                results[k].append(process_time_ns() - start)
                assert actual == expected
        print(classes, boxes, "CPU ns median/min/max:", [
            (median(values), min(values), max(values)) for values in results
        ], "raw:", results)


if __name__ == "__main__":
    main()
