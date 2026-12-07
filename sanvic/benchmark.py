"""Reproducible, isolated resource benchmark on non-person synthetic video."""

import argparse
import json
import math
import platform
import statistics
import subprocess
import sys
import time
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from . import __version__
from .engine import Engine, Settings
from .synthetic import frames
from .object_dataset import new_output
from .resources import peak_rss_bytes


CONFIGURATIONS = {
    "fixed": Settings(idle_fps=25, active_fps=25),
    "adaptive": Settings(idle_fps=2, active_fps=10),
}
OPENCV_THREADS_REQUESTED = 1
METRICS = (
    "cpu_seconds",
    "wall_seconds",
    "peak_rss_bytes",
    "peak_buffer_payload_bytes",
    "sample_fraction",
    "throughput_input_fps",
)


def _validate(seconds: float, repeats: int) -> None:
    if not math.isfinite(seconds) or not 1 <= seconds <= 120:
        raise ValueError("Duration must be between 1 and 120 seconds")
    if type(repeats) is not int or not 1 <= repeats <= 20:
        raise ValueError("Repetitions must be between 1 and 20")


def run_trial(mode: str, seconds: float) -> dict:
    """Measure a single trial; call in a fresh process for independent peak RSS."""
    _validate(seconds, 1)
    if mode not in CONFIGURATIONS:
        raise ValueError("Unknown configuration")
    cv2.setNumThreads(OPENCV_THREADS_REQUESTED)
    cv2.ocl.setUseOpenCL(False)
    engine = Engine(CONFIGURATIONS[mode])
    start_wall = time.perf_counter()
    start_cpu = time.process_time()
    for timestamp, frame in frames(seconds):
        engine.process(frame, timestamp)
    cpu = time.process_time() - start_cpu
    wall = time.perf_counter() - start_wall
    return {
        **engine.stats(),
        "mode": mode,
        "opencv_threads_reported": cv2.getNumThreads(),
        "opencl": cv2.ocl.useOpenCL(),
        "cpu_seconds": cpu,
        "wall_seconds": wall,
        "peak_rss_bytes": peak_rss_bytes(),
        "throughput_input_fps": engine.frames / max(wall, 1e-12),
    }


def _isolated_trial(mode: str, seconds: float) -> dict:
    command = [
        sys.executable,
        "-m",
        "sanvic.benchmark",
        "--worker",
        mode,
        "--seconds",
        str(seconds),
    ]
    completed = subprocess.run(
        command, check=True, capture_output=True, text=True, timeout=300
    )
    return json.loads(completed.stdout)


def summarize(trials: list[dict]) -> dict:
    """Return descriptive statistics; unavailable measurements stay null."""
    summary = {}
    for mode in CONFIGURATIONS:
        group = [trial for trial in trials if trial["mode"] == mode]
        metrics = {}
        for key in METRICS:
            values = [trial[key] for trial in group if trial[key] is not None]
            metrics[key] = (
                {
                    "median": statistics.median(values),
                    "min": min(values),
                    "max": max(values),
                    "n": len(values),
                }
                if values
                else None
            )
        summary[mode] = metrics
    return summary


def benchmark(seconds: float = 24, repeats: int = 5) -> dict:
    """Alternate trial order to reduce systematic warm-up/order effects."""
    _validate(seconds, repeats)
    trials = []
    for index in range(repeats):
        order = ("fixed", "adaptive") if index % 2 == 0 else ("adaptive", "fixed")
        for mode in order:
            trials.append({"repetition": index + 1, **_isolated_trial(mode, seconds)})
    reported_threads = {trial["opencv_threads_reported"] for trial in trials}
    opencl_states = {trial["opencl"] for trial in trials}
    threads = reported_threads.pop() if len(reported_threads) == 1 else None
    return {
        "schema_version": 1,
        "environment": {
            "sanvic": __version__,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "opencv": cv2.__version__,
            "os": platform.system(),
            "architecture": platform.machine(),
            "opencv_threads_requested": OPENCV_THREADS_REQUESTED,
            "opencv_threads_reported": threads,
            "opencv_threads": threads,
            "opencl": opencl_states.pop() if len(opencl_states) == 1 else None,
        },
        "input": {"source": "synthetic_rectangle", "seconds": seconds, "fps": 25},
        "configurations": {name: asdict(cfg) for name, cfg in CONFIGURATIONS.items()},
        "repeats_per_mode": repeats,
        "trials": trials,
        "summary": summarize(trials),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=24)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--worker", choices=CONFIGURATIONS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        with ExitStack() as publication:
            report = (
                publication.enter_context(new_output(args.report))
                if args.report
                else None
            )
            result = (
                run_trial(args.worker, args.seconds)
                if args.worker
                else benchmark(args.seconds, args.repeats)
            )
            output = json.dumps(result, indent=2, allow_nan=False)
            if report is not None:
                report.write(output + "\n")
        print(output)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Benchmark: {exc}\n")


if __name__ == "__main__":
    main()
