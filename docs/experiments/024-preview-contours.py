"""Synthetic preview cost only; no claim about real masks or inference."""
import json
import platform
import statistics
import time

import cv2
import numpy as np
from sanvic import preview_contours as pc


def main():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    frame = np.full((480, 640, 3), (25, 30, 35), np.uint8)
    cv2.ellipse(frame, (320, 240), (65, 110), 0, 0, 360, (180, 90, 230), -1)
    box = (220., 100., 420., 380.)
    view = frame.copy()

    def run(side):
        if side is None:
            cv2.rectangle(view, (220, 100), (420, 380), (0, 200, 255), 2)
            return
        pc.MAX_SIDE = side
        contour = pc.approximate_contour(frame, box)
        if contour is None:
            raise RuntimeError('Expected contour for artificial ellipse')
        cv2.polylines(view, [contour], True, (0, 200, 255), 2)

    sizes = [None, 96, 192]
    results = {str(s): [] for s in sizes}
    try:
        for i in range(7):
            for side in sizes if i % 2 == 0 else reversed(sizes):
                run(side)
                start = time.process_time_ns()
                for _ in range(30):
                    run(side)
                results[str(side)].append((time.process_time_ns() - start) / 30)
    finally:
        pc.MAX_SIDE = 96
    print(json.dumps({
        'python': platform.python_version(), 'platform': platform.platform(),
        'opencv': cv2.__version__, 'numpy': np.__version__, 'threads_reported': cv2.getNumThreads(),
        'cpu': next((l.split(':', 1)[1].strip() for l in open('/proc/cpuinfo') if l.startswith('model name')), 'unknown'),
        'repetitions': 7, 'calls_per_repetition': 30,
        'cpu_ns_per_call': results,
        'medians_ns': {s: statistics.median(v) for s, v in results.items()},
    }, indent=2))


if __name__ == '__main__':
    main()
