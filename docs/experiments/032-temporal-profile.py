"""Measure local clocks, synthetic coverage and the cost of retaining it."""

import gc
import json
import math
import platform
import random
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path

import cv2
import numpy as np

from sanvic.sources import open_source
from sanvic.temporal import (
    SessionClock,
    SessionTimeline,
    TemporalError,
    ns_from_fraction,
    ns_from_seconds,
)


def distribution(values):
    ordered = sorted(values)
    center = statistics.median(ordered)
    return {
        "n": len(ordered),
        "min": ordered[0],
        **{
            name: ordered[math.ceil(len(ordered) * percentile) - 1]
            for name, percentile in (("p50", .50), ("p95", .95), ("p99", .99))
        },
        "max": ordered[-1],
        "median_absolute_deviation": statistics.median(
            abs(value - center) for value in ordered
        ),
    }


def deltas(timestamps):
    return [end - start for start, end in zip(timestamps, timestamps[1:])]


def monotonic_sample():
    ticks = [time.monotonic_ns() for _ in range(10_001)]
    return distribution(deltas(ticks))


def file_sample(path):
    fps = 30
    expected_count = 300
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    try:
        if not writer.isOpened():
            raise RuntimeError("The OpenCV build does not provide an MJPG writer")
        for index in range(expected_count):
            writer.write(np.full((48, 64, 3), index % 256, dtype=np.uint8))
    finally:
        writer.release()

    with open_source(str(path), seconds=11) as source:
        decoded = [ns_from_seconds(timestamp) for timestamp, _ in source.frames]
        diagnostics = source.diagnostics
    if diagnostics is None or len(decoded) != expected_count:
        raise RuntimeError("The decoded trace does not match the fixture length")
    expected = [ns_from_fraction(index, fps) for index in range(expected_count)]
    return {
        "backend": diagnostics.backend,
        "reported_fps": diagnostics.reported_fps,
        "reported_frames": diagnostics.backend_timestamp_frames,
        "estimated_frames": diagnostics.estimated_timestamp_frames,
        "termination": diagnostics.termination,
        "period_ns": distribution(deltas(decoded)),
        "absolute_position_error_ns": distribution(
            abs(actual - reference) for actual, reference in zip(decoded, expected, strict=True)
        ),
    }


def synthetic_sample(seed, threshold_ns):
    rng = random.Random(seed)
    period = 40_000_000
    omitted = {121, 122, 123, 241, 361}
    clock = SessionClock("fixture", "first", "synthetic", "generated", 1)
    timeline = SessionTimeline(clock, threshold_ns)
    intervals = []
    jitter = []
    previous = None
    for index in range(500):
        if index in omitted:
            continue
        offset = 0 if index == 0 else rng.randint(-2_000_000, 2_000_000)
        timestamp = period * index + offset
        jitter.append(offset)
        planned_inference = index % 5 == 1
        timeline.observe(timestamp, index, "observation" if planned_inference else "skipped")
        if previous is not None:
            prior_index, prior_timestamp = previous
            intervals.append(timestamp - prior_timestamp)
            if planned_inference and index == prior_index + 1 and intervals[-1] <= threshold_ns:
                # This is an explicit simulated interval, not a measured model call.
                timeline.observe_inference(prior_timestamp, timestamp)
        previous = index, timestamp

    assert previous is not None
    timeline.observe(previous[1], 500, "abstain")  # Tie preserves both observations.
    try:
        timeline.observe(0, 501)
    except TemporalError as error:
        if error.code != "session_reset_required":
            raise
    else:
        raise RuntimeError("Timestamp regression must require a reset")
    restarted = timeline.reset(SessionClock("fixture", "second", "synthetic", "generated", 1))
    restarted.observe(0, 0)
    old = timeline.report()
    new = restarted.close("cancelled")
    closed_gaps = [gap.duration_ns for gap in old.gaps if gap.end_ns is not None]
    assert old.censored_tail is not None and new.covered_ns == 0
    return {
        "seed": seed,
        "threshold_ns": threshold_ns,
        "generated_resolution_ns": 1,
        "source_slots": 500,
        "omitted_source_slots": len(omitted),
        "observations": old.observations,
        "ties": old.ties,
        "status_counts": dict(old.status_counts),
        "period_ns": distribution(intervals),
        "injected_jitter_ns": distribution(jitter),
        "closed_gaps": len(closed_gaps),
        "gap_duration_ns": sum(closed_gaps),
        "capture_covered_ns": old.covered_ns,
        "simulated_inference_covered_ns": old.inference_covered_ns,
        "tail_reason": old.censored_tail.reason,
        "new_session_covered_ns": new.covered_ns,
    }


def memory_sample(count):
    def build_history():
        clock = SessionClock("source", "session", "synthetic", "generated", 1)
        timeline = SessionTimeline(clock, 2)
        for index in range(count):
            start = 4 * index
            timeline.observe(start, 2 * index)
            timeline.observe(start + 1, 2 * index + 1)
            timeline.observe_inference(start, start + 1)
        return timeline

    timeline = build_history()
    started = time.process_time_ns()
    timeline.close("cancelled")
    close_cpu_ns = time.process_time_ns() - started
    del timeline

    gc.collect()
    tracemalloc.start()
    try:
        timeline = build_history()
        before, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        report = timeline.close("cancelled")
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(report.intervals) == len(report.inference_intervals) == len(report.gaps) == count
    assert report.covered_ns == report.inference_covered_ns == count
    return {"before_bytes": before, "retained_bytes": retained, "peak_bytes": peak,
            "close_cpu_ns": close_cpu_ns}


def main():
    with tempfile.TemporaryDirectory(prefix="sanvic-temporal-") as directory:
        path = Path(directory)
        files = [file_sample(path / f"synthetic-{index}.avi") for index in range(3)]
    print(json.dumps({
        "platform": platform.platform(),
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "monotonic_reported_resolution_ns": ns_from_seconds(
            time.get_clock_info("monotonic").resolution
        ),
        "monotonic_delta_ns": [monotonic_sample() for _ in range(3)],
        "generated_cfr_file": files,
        "synthetic": [synthetic_sample(seed, gap) for seed in range(3)
                      for gap in (40_000_000, 80_000_000, 84_000_000)],
        "history": {count: [memory_sample(count) for _ in range(3)]
                    for count in (1_000, 10_000, 100_000)},
    }, indent=2))


if __name__ == "__main__":
    main()
