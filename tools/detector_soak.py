"""Opt-in repeated inference diagnostic on generated, non-person images."""

import argparse
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import platform
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.detection import DetectionSession, ObjectDetector, YoloXDetector
from sanvic.nanodet import NanoDetDetector
from sanvic.object_dataset import new_output
from sanvic.synthetic import stop_sign_frame
from tools.detector_soak_memory import sample_soak_memory


def _validate(blocks: int, cycles: int, retention: int) -> None:
    if (type(blocks) is not int or not 2 <= blocks <= 1440
            or type(cycles) is not int or not 1 <= cycles <= 120
            or 3 * blocks * cycles > 100_000
            or type(retention) is not int or not 1 <= retention <= 64):
        raise ValueError("Invalid diagnostic budget")


def _digest(frame: np.ndarray) -> str:
    return sha256(memoryview(frame) if frame.flags.c_contiguous else frame.tobytes()).hexdigest()


def run_soak(
    detector: ObjectDetector,
    sample_memory: Callable[[], dict],
    *,
    blocks: int = 3,
    cycles: int = 2,
    retention: int = 16,
    block_observer: Callable[[int, int, int], None] | None = None,
) -> dict:
    """One detector and session, bounded state, identical ordered input blocks.

    Each cycle has three forwards and three intentional rate-limited inputs.
    Times on the session are generated, not wall deadlines. The first block
    is the reference (including any native warm-up); hashes compare outputs
    exactly within the same process, not accuracy or cross-host equivalence.
    """
    _validate(blocks, cycles, retention)
    sign = stop_sign_frame()
    frames = (np.zeros_like(sign), sign, np.roll(sign, 64, axis=1))
    for frame in frames:
        frame.setflags(write=False)
    digests = tuple(_digest(frame) for frame in frames)
    session = DetectionSession(detector, max_frames=retention, max_fps=1)
    results = []
    baseline = None
    for block in range(blocks):
        digest = sha256()
        started, cpu = perf_counter_ns(), process_time_ns()
        before_inference = session.inference_wall_seconds
        before_detections = session.detections_total
        for cycle in range(cycles):
            for i, frame in enumerate(frames):
                timestamp = float(3 * (block * cycles + cycle) + i)
                detections = session.observe(frame, timestamp)
                if detections is None or session.observe(frame, timestamp + .5) is not None:
                    raise RuntimeError("Unexpected inference admission")
                # Retain no output history beyond the bounded session.
                digest.update(json.dumps([asdict(d) for d in detections],
                                         sort_keys=True, allow_nan=False).encode())
                digest.update(b"\n")
        ended, cpu = perf_counter_ns(), process_time_ns() - cpu
        wall = ended - started
        if tuple(_digest(frame) for frame in frames) != digests:
            raise RuntimeError("Detector changed a generated input")
        summary = session.summary()
        count = (block + 1) * cycles * len(frames)
        retained = min(retention, count)
        if (summary["frames_inferred"] != count
                or summary["rate_limited_selected_frames"] != count
                or summary["retained_frames"] != retained
                or summary["evicted_frames"] != count - retained):
            raise RuntimeError("Unexpected session accounting or retention")
        current = digest.hexdigest()
        if baseline is None:
            baseline = current
        results.append(dict(
            block=block, output_sha256=current, matches_first=current == baseline,
            forwards=cycles * len(frames), rate_limited=cycles * len(frames),
            detections=session.detections_total - before_detections,
            retained=retained, evicted=count - retained, wall_ns=wall, cpu_ns=cpu,
            inference_wall_seconds=session.inference_wall_seconds - before_inference,
            memory=sample_memory(),
        ))
        if block_observer is not None:
            block_observer(block, started, ended)
    return dict(
        kind="synthetic_detector_soak", schema_version=1,
        model=detector.metadata(), inputs_sha256=list(digests),
        source="generated_black_stop_shifted_stop", input_payload_bytes=sum(f.nbytes for f in frames),
        generated_clock=True, blocks=results, cycles_per_block=cycles, retention=retention,
        forwards=session.frames_inferred, rate_limited=session.rate_limited_frames,
        deterministic_outputs=all(row["matches_first"] for row in results),
        memory_available=all(row["memory"]["status"] == "available" for row in results),
        physical_validated=False, semantic_accuracy_validated=False,
    )


def main(
    argv: list[str] | None = None,
    *,
    block_observer: Callable[[int, int, int], None] | None = None,
) -> int:
    from tools.physical_host_preflight import checkout_revision, process_memory

    sample_memory = partial(sample_soak_memory, process_memory)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detector", choices=("yolox-s", "nanodet"), required=True)
    parser.add_argument("--model", type=Path, required=True, help="Verified local ONNX file")
    parser.add_argument("--report", type=Path, required=True, help="New local JSON path")
    parser.add_argument("--blocks", type=int, default=3)
    parser.add_argument("--cycles", type=int, default=2)
    parser.add_argument("--retention", type=int, default=16)
    args = parser.parse_args(argv)
    try:
        _validate(args.blocks, args.cycles, args.retention)
        with new_output(args.report) as destination:
            # With Apple's GCD a positive request can still leave all CPUs
            # enabled. Match the local archive worker's serial profile.
            cv2.setNumThreads(0)
            cv2.ocl.setUseOpenCL(False)
            if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
                raise RuntimeError("Serial OpenCV CPU profile unavailable")
            before = sample_memory()
            factory = YoloXDetector if args.detector == "yolox-s" else NanoDetDetector
            detector = factory(args.model)
            loaded = sample_memory()
            report = run_soak(detector, sample_memory, blocks=args.blocks,
                              cycles=args.cycles, retention=args.retention,
                              block_observer=block_observer)
            report.update(
                revision=checkout_revision(),
                environment=dict(os=platform.system(), architecture=platform.machine(),
                                 python=platform.python_version(), numpy=np.__version__,
                                 opencv=cv2.__version__, opencv_threads=cv2.getNumThreads(),
                                 opencl=cv2.ocl.useOpenCL()),
                memory_before_load=before, memory_after_load=loaded,
                verified_local_adapter=True,
            )
            report["memory_available"] = (report["memory_available"]
                                          and before["status"] == loaded["status"] == "available")
            json.dump(report, destination, allow_nan=False, indent=2)
            destination.write("\n")
    except (OSError, ValueError, RuntimeError, cv2.error) as error:
        parser.error(str(error))
    print(json.dumps({key: report[key] for key in ("forwards", "rate_limited",
                     "deterministic_outputs", "memory_available")}, allow_nan=False))
    return 0 if report["deterministic_outputs"] and report["memory_available"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
