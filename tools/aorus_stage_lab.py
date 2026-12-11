"""Time independent preview stages on generated pixels; no camera or physical replay."""

import argparse
from collections.abc import Callable
from dataclasses import dataclass, field
from io import BytesIO
import json
import math
from pathlib import Path
import platform
from time import get_clock_info, perf_counter_ns, process_time_ns
from typing import TypeVar

import cv2
import numpy as np

from sanvic.detection import Detection, DetectionSettings, YoloXDetector
from sanvic.preview import PreviewState, draw_overlay
from sanvic.preview_contours import approximate_contour
from tools.physical_host_preflight import process_memory


_T = TypeVar("_T")
_BOX = Detection(39, "bottle", 1., (105., 75., 215., 165.))


@dataclass
class Timing:
    wall: list[int] = field(default_factory=list)
    cpu: list[int] = field(default_factory=list)

    def run(self, action: Callable[[], _T]) -> _T:
        wall, cpu = perf_counter_ns(), process_time_ns()
        try:
            return action()
        finally:
            self.wall.append(perf_counter_ns() - wall)
            self.cpu.append(process_time_ns() - cpu)

    def report(self) -> dict:
        return {"calls": len(self.wall), "wall_ns": _distribution(self.wall),
                "cpu_ns": _distribution(self.cpu)}


def _distribution(samples: list[int]) -> dict[str, int | None]:
    ordered = sorted(samples)
    count = len(ordered)
    return {
        "total": sum(ordered), "max": ordered[-1] if count else None,
        **{f"p{p}": ordered[math.ceil(p * count / 100) - 1] if count >= minimum else None
           for p, minimum in ((50, 2), (95, 20), (99, 100))},
    }


def _encoded_fixture() -> bytes:
    frame = np.full((240, 320, 3), (55, 62, 70), dtype=np.uint8)
    cv2.ellipse(frame, (160, 120), (48, 34), -15, 0, 360, (180, 90, 20), -1)
    ok, encoded = cv2.imencode(".png", frame)
    if not ok:
        raise ValueError("could not prepare generated fixture")
    return encoded.tobytes()


def _capture(source: BytesIO) -> np.ndarray:
    source.seek(0)
    frame = cv2.imdecode(np.frombuffer(source.read(), dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("could not decode generated fixture")
    return frame


def _present(frame: np.ndarray, polygon: np.ndarray | None) -> None:
    view = frame.copy()
    if polygon is not None:
        cv2.polylines(view, [polygon], True, (255, 255, 0), 2, cv2.LINE_AA)
    draw_overlay(view, PreviewState((_BOX,), False, 0.))


def run(frames: int, weights: Path | None, threads: int) -> dict:
    if not 1 <= frames <= 256 or threads not in (1, 2, 4):
        raise ValueError("expected 1–256 frames and 1, 2 or 4 OpenCV threads")
    cv2.setNumThreads(threads)
    cv2.ocl.setUseOpenCL(False)
    memory_before = process_memory()
    stages = {name: Timing() for name in (
        "prepare", "model_load", "capture_decode", "inference", "contours", "presentation", "close",
    )}
    start, cpu = perf_counter_ns(), process_time_ns()
    source = stages["prepare"].run(lambda: BytesIO(_encoded_fixture()))
    detector = None
    proposals = polygons = processed = 0

    def close() -> None:
        nonlocal detector
        try:
            source.close()
        finally:
            detector = None

    try:
        detector = (stages["model_load"].run(lambda: YoloXDetector(weights, DetectionSettings()))
                    if weights is not None else None)
        for _ in range(frames):
            frame = stages["capture_decode"].run(lambda: _capture(source))
            if detector is not None:
                proposals += len(stages["inference"].run(lambda: detector.detect(frame)))
            polygon = stages["contours"].run(lambda: approximate_contour(frame, _BOX.box_xyxy))
            polygons += polygon is not None
            stages["presentation"].run(lambda: _present(frame, polygon))
            processed += 1
    finally:
        stages["close"].run(close)
    wall_ns = perf_counter_ns() - start
    cpu_ns = process_time_ns() - cpu
    return {
        "platform": platform.platform(), "python": platform.python_version(),
        "opencv": cv2.__version__, "opencv_threads_requested": threads,
        "opencv_threads_effective": cv2.getNumThreads(), "opencl": cv2.ocl.useOpenCL(),
        "source": "generated_png_in_memory", "frames": processed, "frames_requested": frames,
        "frames_omitted": frames - processed, "source_closed": source.closed,
        "inferences": len(stages["inference"].wall),
        "inferences_omitted": frames - len(stages["inference"].wall),
        "inference": "yolox-s" if weights is not None else "not_run",
        "detector_proposals": proposals, "fixture_polygons": polygons,
        "presentation": "offscreen_fixture_overlay",
        "stages": {name: value.report() for name, value in stages.items()},
        "wall_ns": wall_ns, "cpu_ns": cpu_ns,
        "wall_unattributed_ns": wall_ns - sum(sum(stage.wall) for stage in stages.values()),
        "cpu_unattributed_ns": cpu_ns - sum(sum(stage.cpu) for stage in stages.values()),
        "cpu_clock_resolution_ns": get_clock_info("process_time").resolution * 1e9,
        "memory_before": memory_before, "memory_after": process_memory(),
        "physical_budget_validated": False, "energy": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--weights", type=Path, help="optional approved local YOLOX-S ONNX file")
    parser.add_argument("--threads", type=int, choices=(1, 2, 4), default=1)
    args = parser.parse_args(argv)
    try:
        report = run(args.frames, args.weights, args.threads)
    except (OSError, ValueError, RuntimeError, cv2.error) as error:
        parser.error(str(error))
    print(json.dumps(report, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
