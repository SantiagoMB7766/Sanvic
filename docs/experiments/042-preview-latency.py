"""Instrument the real CLI on synthetic input; no camera or physical GUI timing."""

import argparse
import io
import json
import math
import sys
import time
from contextlib import ExitStack, contextmanager, redirect_stdout
from dataclasses import replace
from functools import wraps
from pathlib import Path
from unittest.mock import patch

from sanvic import cli, detection, nanodet

PROFILES = ("boxes", "fast", "balanced", "standard")


def distribution_ns(values):
    """Nearest-rank quantiles; empty stages are missing, not zero latency."""
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)

    def quantile(p):
        return ordered[math.ceil(p * n) - 1] / 1e6

    return {
        "n": n,
        "p50_ms": quantile(0.50),
        "p95_ms": quantile(0.95),
        "p99_ms": quantile(0.99),
        "max_ms": ordered[-1] / 1e6,
    }


def summarize(rows):
    groups = {
        "all": rows,
        "inferred": [row for row in rows if "detector" in row],
        "not_inferred": [row for row in rows if "detector" not in row],
    }
    result = {}
    for name, group in groups.items():
        stages = sorted({key for row in group for key in row})
        result[name] = {
            "frames": len(group),
            "stages": {
                key: distribution_ns([row[key] for row in group if key in row])
                for key in stages
            },
        }
    return result


def profile_trial(seconds=4, model=None, detector="yolox-s", profile="boxes", threads=1):
    if type(seconds) is not int or not 1 <= seconds <= 24:
        raise ValueError("seconds must be an integer in [1,24]")
    if profile not in PROFILES or detector not in ("yolox-s", "nanodet"):
        raise ValueError("Unknown profile or detector")
    if type(threads) is not int or threads not in (1, 2, 4):
        raise ValueError("threads must be 1, 2 or 4")
    if model is None and (profile != "boxes" or detector != "yolox-s"):
        raise ValueError("Contours and alternative detectors require an explicit local model")

    rows = []
    current = None
    frame_start = 0
    original_source = cli.open_source

    def timed(function, stage):
        @wraps(function)
        def wrapped(*args, **kwargs):
            start = time.perf_counter_ns()
            try:
                return function(*args, **kwargs)
            finally:
                if current is not None:
                    current[stage] = current.get(stage, 0) + time.perf_counter_ns() - start
        return wrapped

    def frames(stream):
        nonlocal current, frame_start
        iterator = iter(stream)
        while True:
            frame_start = time.perf_counter_ns()
            try:
                item = next(iterator)
            except StopIteration:
                return
            current = {"source_generation": time.perf_counter_ns() - frame_start}
            yield item
            if current is not None:
                raise RuntimeError("CLI did not complete the simulated presentation step")

    @contextmanager
    def measured_source(*args, **kwargs):
        with original_source(*args, **kwargs) as source:
            yield replace(source, frames=frames(source.frames))

    def fake_wait_key(_delay):
        nonlocal current
        if current is None:
            raise RuntimeError("Presentation outside a frame")
        current["frame_total"] = time.perf_counter_ns() - frame_start
        if "detector" in current:
            # Inclusive detector minus measured children. Not a direct forward timer:
            # includes setInput, validation, native inference and wrapper overhead.
            other = current["detector"] - current.get("prepare", 0) - current.get("decode", 0)
            if other < 0:
                raise RuntimeError("Nested stage timing is inconsistent")
            current["detector_other"] = other
        rows.append(current)
        current = None
        return -1

    argv = [
        "sanvic.cli", "--source", "synthetic_stop_sign",
        "--seconds", str(seconds), "--preview", "--opencv-threads", str(threads),
    ]
    if model is not None:
        argv += ["--model", str(model), "--detector", detector]
    if profile != "boxes":
        argv += ["--preview-contours", "--preview-contour-profile", profile]

    adapter = detection if detector == "yolox-s" else nanodet
    detector_class = cli.YoloXDetector if detector == "yolox-s" else cli.NanoDetDetector
    stdout = io.StringIO()
    original_threads = cli.cv2.getNumThreads()
    original_opencl = cli.cv2.ocl.useOpenCL()
    try:
        with ExitStack() as stack:
            for owner, name, stage in (
                (cli.Engine, "process", "engine"),
                (cli.DetectionSession, "observe", "session"),
                (detector_class, "detect", "detector"),
                (adapter, "prepare_input", "prepare"),
                (adapter, "decode_output", "decode"),
                (cli.EpisodeSegmenter, "update", "episode"),
                (cli.PreviewCache, "observe", "preview_cache"),
                (cli.ContourCache, "resolve", "contours"),
                (cli, "draw_overlay", "overlay"),
            ):
                stack.enter_context(patch.object(owner, name, timed(getattr(owner, name), stage)))
            stack.enter_context(patch.object(cli, "open_source", measured_source))
            stack.enter_context(patch.object(cli.cv2, "imshow", lambda *_args: None))
            stack.enter_context(patch.object(cli.cv2, "waitKey", fake_wait_key))
            stack.enter_context(patch.object(cli.cv2, "destroyAllWindows", lambda: None))
            stack.enter_context(patch.object(sys, "argv", argv))
            stack.enter_context(redirect_stdout(stdout))
            cli.cv2.setRNGSeed(42)
            started = time.perf_counter_ns()
            cli.main()
            caller_wall_ms = (time.perf_counter_ns() - started) / 1e6
    finally:
        cli.cv2.setNumThreads(original_threads)
        cli.cv2.ocl.setUseOpenCL(original_opencl)

    report = json.loads(stdout.getvalue())
    objects = report["object_detection"]
    inferred = sum("detector" in row for row in rows)
    if len(rows) != report["input_frames"] or inferred != objects.get("frames_inferred", 0):
        raise RuntimeError("Instrumentation counts do not match CLI counters")
    if model is not None and not inferred:
        raise RuntimeError("No neural inference observed")
    return {
        "schema_version": 1,
        "source": "synthetic_stop_sign",
        "gui": "simulated_no_physical_display",
        "duration_source_seconds": seconds,
        "profile": profile,
        "detector": detector if model is not None else None,
        "model_sha256": objects.get("model_sha256"),
        "environment": report["environment"],
        "input_frames": len(rows),
        "inferred_frames": inferred,
        "detections_counted_across_frames": objects.get("detections_counted_across_frames", 0),
        "load_wall_seconds": objects.get("load_wall_seconds"),
        "caller_wall_ms": caller_wall_ms,
        "cli_wall_seconds": report["wall_seconds"],
        "cli_cpu_seconds": report["cpu_seconds"],
        "resources": report["resources"],
        "groups": summarize(rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=4)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--detector", choices=("yolox-s", "nanodet"), default="yolox-s")
    parser.add_argument("--profile", choices=PROFILES, default="boxes")
    parser.add_argument("--threads", type=int, choices=(1, 2, 4), default=1)
    args = parser.parse_args()
    print(json.dumps(profile_trial(**vars(args)), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
