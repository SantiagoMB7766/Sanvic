"""Compare Santiago's proposed partition scan against the current close path."""

import argparse
from dataclasses import replace
import gc
import inspect
import json
import os
import platform
import random
import resource
import subprocess
import sys
from textwrap import dedent, indent
import time
import tracemalloc
from unittest.mock import patch

from sanvic import temporal


# Candidate from Santiago's #141 comment 7527773371. Replace only this
# partition check in a disposable process; use production validation elsewhere.
LINEAR = """\
i = j = 0
n = len(self.intervals)
m = len(self.gaps) - int(bool(self.gaps) and self.gaps[-1].end_ns is None)
cursor = first
while i < n or j < m:
    if j == m or (i < n and self.intervals[i].start_ns <= self.gaps[j].start_ns):
        span = self.intervals[i]
        i += 1
    else:
        span = self.gaps[j]
        j += 1
    end = span.end_ns
    if end is None or span.start_ns != cursor or end > last:
        raise TemporalError("invalid_coverage")
    cursor = end
if cursor != last:
    raise TemporalError("invalid_coverage")
"""


def validators():
    source = dedent(inspect.getsource(temporal.CoverageReport.__post_init__))
    begin = source.index("    spans = [(interval.start_ns")
    end = source.index("    if self.gaps and self.gaps[-1].end_ns is None:", begin)
    original = dedent(source[begin:end])
    assert "spans.sort()" in original and "(not spans or cursor != last)" in original
    namespace = vars(temporal).copy()
    exec(source[:begin] + indent(LINEAR, "    ") + source[end:], namespace)
    for name, block in (("current", original), ("linear", LINEAR)):
        exec(f"def {name}(self, first, last):\n" + indent(block, "    "), namespace)
    return namespace["__post_init__"], {name: namespace[name] for name in ("current", "linear")}


def history(count, merge=False):
    clock = temporal.SessionClock("source", "first", "synthetic", "generated", 1)
    timeline = temporal.SessionTimeline(clock, 2)
    for index in range(count):
        start = 2 * index if merge else 4 * index
        timeline.observe(start, 3 * index, "observation")
        timeline.observe(start, 3 * index + 1, "abstain" if index % 2 else "skipped")
        timeline.observe(start + 1, 3 * index + 2, "error")
        timeline.observe_inference(start, start + 1)
    return timeline


def signature(count, validator, merged=False):
    timeline = history(count, merged)
    with patch.object(temporal.CoverageReport, "__post_init__", validator):
        next_session = timeline.reset(temporal.SessionClock("source", "next", "synthetic", "generated", 1))
        next_session.observe(0, 0)
        return timeline.report(), next_session.close("cancelled")


def verify(candidate):
    original = temporal.CoverageReport.__post_init__
    for size, merged in ((0, False), (1, False), (1000, True), (100_000, False)):
        assert signature(size, original, merged) == signature(size, candidate, merged)
    rng = random.Random(48)
    valid, _ = signature(32, original)

    def outcome(validator, changes):
        with patch.object(temporal.CoverageReport, "__post_init__", validator):
            try:
                return replace(valid, **changes)
            except temporal.TemporalError as error:
                return error.code

    for _ in range(1000):
        changes = {
            "intervals": tuple(span for span in valid.intervals if rng.randrange(12)),
            "gaps": tuple(gap for gap in valid.gaps if rng.randrange(12)),
        }
        assert outcome(original, changes) == outcome(candidate, changes)
    for changes in ({"last_ns": valid.last_ns + 1}, {"first_ns": 1},
                    {"intervals": (temporal.Interval(0, 2),) + valid.intervals[1:]},
                    {"inference_intervals": (temporal.Interval(0, 2),)}):
        assert outcome(original, changes) == outcome(candidate, changes) == "invalid_coverage"


def rss_bytes():
    return 1024 * int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())]))


def high_water_bytes():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def worker(variant, size):
    candidate, partitions = validators()
    validator = candidate if variant == "linear" else temporal.CoverageReport.__post_init__
    with patch.object(temporal.CoverageReport, "__post_init__", validator):
        timeline = history(size)
        rss_before = rss_bytes()
        high_before = high_water_bytes()
        cpu = time.process_time_ns()
        wall = time.perf_counter_ns()
        report = timeline.close("cancelled")
        close_wall = time.perf_counter_ns() - wall
        close_cpu = time.process_time_ns() - cpu
        high_after = high_water_bytes()
        rss_retained = rss_bytes()
        assert len(report.intervals) == len(report.inference_intervals) == len(report.gaps) == size
        assert report.covered_ns == report.inference_covered_ns == size

        gc.collect()
        tracemalloc.start()
        partitions[variant](report, report.first_ns, report.last_ns)
        _, auxiliary = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        del timeline, report

        gc.collect()
        tracemalloc.start()
        timeline = history(size)
        traced_before, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        report = timeline.close("cancelled")
        traced_retained, traced_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert report.covered_ns == report.inference_covered_ns == size
    return {
        "cpu_ns": close_cpu, "wall_ns": close_wall, "partition_auxiliary_peak_bytes": auxiliary,
        "rss_before_bytes": rss_before, "rss_retained_bytes": rss_retained,
        "process_high_water_before_bytes": high_before, "process_high_water_after_bytes": high_after,
        "python_before_bytes": traced_before, "python_retained_bytes": traced_retained,
        "python_close_peak_bytes": traced_peak,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, metavar=("VARIANT", "SIZE"))
    args = parser.parse_args()
    if args.worker:
        variant, count = args.worker
        print(json.dumps(worker(variant, int(count))))
        return
    if sys.platform not in {"darwin", "linux"}:
        parser.error("RSS reporting requires macOS or Linux")
    candidate, _ = validators()
    verify(candidate)
    results = {}
    for size in (1_000, 10_000, 100_000):
        samples = {"current": [], "linear": []}
        for repetition in range(3):
            order = tuple(samples) if repetition % 2 == 0 else tuple(reversed(samples))
            for variant in order:
                result = subprocess.check_output(
                    [sys.executable, __file__, "--worker", variant, str(size)], text=True, timeout=120
                )
                samples[variant].append(json.loads(result))
        results[size] = samples
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "equivalence_cases": 1008, "results": results}, indent=2))


if __name__ == "__main__":
    main()
