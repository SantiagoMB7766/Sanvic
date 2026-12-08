"""Isolated comparison of ordered, positive, non-overlapping intervals."""
from dataclasses import dataclass
import json
import platform
import random
import statistics
import time
import tracemalloc


@dataclass(frozen=True, slots=True)
class Span:
    start_ns: int
    end_ns: int


def before(capture, inference):
    for interval in inference:
        if not any(
            covered.start_ns <= interval.start_ns
            and interval.end_ns <= covered.end_ns
            for covered in capture
        ):
            return False
    return True


def after(capture, inference):
    i = 0
    for interval in inference:
        while i < len(capture) and capture[i].end_ns <= interval.start_ns:
            i += 1
        if i == len(capture) or not (
            capture[i].start_ns <= interval.start_ns
            and interval.end_ns <= capture[i].end_ns
        ):
            return False
    return True


def fixtures():
    for n in (10, 100, 1000):
        capture = tuple(Span(10*i, 10*i+8) for i in range(n))
        inference = tuple(Span(10*i+1, 10*i+7) for i in range(n))
        yield f"matched_{n}", capture, inference, 10 if n == 1000 else 100
    capture = tuple(Span(10*i, 10*i+8) for i in range(1000))
    yield "early_reject_1000", capture, (Span(8, 9),), 100
    yield "empty_inference_1000", capture, (), 1000


def verify():
    rng = random.Random(48)
    for _ in range(10000):
        n = rng.randrange(21)
        capture = tuple(Span(i*10, i*10+8) for i in range(n))
        if rng.randrange(2):
            inference = tuple(Span(i*10+1, i*10+7) for i in range(n) if rng.randrange(2))
        else:
            points = sorted(rng.sample(range(201), 2*rng.randrange(15)))
            inference = tuple(Span(x,y) for x,y in zip(points[::2],points[1::2]))
        assert before(capture, inference) == after(capture, inference)


def main():
    verify()
    results = {}
    for name, capture, inference, calls in fixtures():
        expected = before(capture, inference)
        assert expected == after(capture, inference)
        samples = {key: {"cpu_ns": [], "peak_bytes": []} for key in ("before", "after")}
        for i in range(7):
            variants = [("before", before), ("after", after)]
            if i % 2:
                variants.reverse()
            for key, fn in variants:
                fn(capture, inference)
                start = time.process_time_ns()
                for _ in range(calls):
                    fn(capture, inference)
                samples[key]["cpu_ns"].append((time.process_time_ns()-start)/calls)
                tracemalloc.start()
                fn(capture, inference)
                samples[key]["peak_bytes"].append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
        for data in samples.values():
            data["median_cpu_ns"] = statistics.median(data["cpu_ns"])
            data["median_peak_bytes"] = statistics.median(data["peak_bytes"])
        results[name] = {"capture": len(capture), "inference": len(inference),
                         "calls": calls, "accepted": expected, **samples}
    print(json.dumps({"python": platform.python_version(), "platform": platform.platform(),
                      "repetitions": 7, "equivalence_cases": 10000,
                      "cases": results}, indent=2))


if __name__ == "__main__":
    main()
