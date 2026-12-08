"""Compare held-overlay costs, not inference, on a synthetic fixed image."""
import json
import platform
import statistics
import time

import cv2
import numpy as np

from sanvic.detection import Detection
from sanvic.preview import ContourCache, PreviewState, draw_overlay


def main():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    frame = np.full((480, 640, 3), (25, 30, 35), np.uint8)
    cv2.ellipse(frame, (320, 240), (65, 110), 0, 0, 360, (180, 90, 230), -1)
    detections = (Detection(0, 'person', .87, (220., 100., 420., 380.)),)
    cache = ContourCache()
    fresh = PreviewState(detections, 0., False)
    held = PreviewState(detections, .5, True)
    polygons = cache.resolve(frame, fresh)
    assert polygons[0] is not None
    view = frame.copy()

    def baseline():
        draw_overlay(view, held, contours=True)

    def cached():
        draw_overlay(view, held, contours=True, contour_cache=cache)

    result = {'box': [], 'cached_contour': []}
    for i in range(7):
        variants = [('box', baseline), ('cached_contour', cached)]
        if i % 2:
            variants.reverse()
        for name, run in variants:
            run()
            start = time.process_time_ns()
            for _ in range(1000):
                run()
            result[name].append((time.process_time_ns() - start) / 1000)
    print(json.dumps({
        'python': platform.python_version(), 'platform': platform.platform(),
        'opencv': cv2.__version__, 'numpy': np.__version__,
        'threads': cv2.getNumThreads(),
        'repetitions': 7, 'calls_per_repetition': 1000,
        'polygon_payload_bytes': polygons[0].nbytes,
        'cpu_ns': result,
        'medians_ns': {k: statistics.median(v) for k, v in result.items()},
    }, indent=2))


if __name__ == '__main__':
    main()
