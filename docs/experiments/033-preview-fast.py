"""Compare visual-only contour profiles on identical synthetic images."""
import json
import platform
import statistics
import time

import cv2
import numpy as np

from sanvic.detection import Detection
from sanvic.preview import ContourCache, PreviewState


def scenes():
    for count in (1, 4):
        image = np.full((480, 640, 3), (25, 30, 35), np.uint8)
        detections = []
        for i in range(count):
            x = 95 + (i % 2) * 300
            y = 110 + (i // 2) * 230
            cv2.ellipse(image, (x, y), (45, 80), 0, 0, 360, (180, 90, 230), -1)
            detections.append(Detection(0, "person", .9, (x-60., y-100., x+60., y+100.)))
        yield count, image, PreviewState(tuple(detections), 0., False)


def main():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    result = {"python": platform.python_version(), "os": platform.platform(),
              "opencv": cv2.__version__, "numpy": np.__version__,
              "threads": cv2.getNumThreads(), "repetitions": 7, "calls_per_rep": 30,
              "scenes": []}
    for count, image, state in scenes():
        caches = {p: ContourCache(profile=p) for p in ("standard", "fast")}
        times = {p: [] for p in caches}
        polygons = {}
        for profile, cache in caches.items():
            cv2.setRNGSeed(42)
            polygons[profile] = cache.resolve(image, state)
        for rep in range(7):
            order = list(caches) if rep % 2 == 0 else list(reversed(caches))
            for profile in order:
                cv2.setRNGSeed(42)
                start = time.process_time_ns()
                for _ in range(30):
                    caches[profile].resolve(image, state)
                times[profile].append((time.process_time_ns() - start) / 30 / 1e6)
        overlaps = []
        for standard, fast in zip(polygons["standard"], polygons["fast"]):
            if standard is None or fast is None:
                overlaps.append(None)
                continue
            a = np.zeros(image.shape[:2], np.uint8)
            b = np.zeros_like(a)
            cv2.fillPoly(a, [standard], 1)
            cv2.fillPoly(b, [fast], 1)
            overlaps.append(float(np.count_nonzero(a & b) / np.count_nonzero(a | b)))
        result["scenes"].append({"objects": count, "cpu_ms": times,
                                 "median_cpu_ms": {p: statistics.median(v) for p, v in times.items()},
                                 "polygon_counts": {p: sum(x is not None for x in v) for p, v in polygons.items()},
                                 "paired_visual_iou": overlaps})
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
