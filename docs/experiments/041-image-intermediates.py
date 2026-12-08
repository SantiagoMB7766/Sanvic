"""Reproduce the exact preprocessor and sampled-median comparisons."""

import statistics
import time
import tracemalloc

import cv2
import numpy as np

from sanvic import detection, nanodet
from sanvic.engine import _compensated_motion


def old_prepare(frame, module):
    h, w = frame.shape[:2]
    n = module.INPUT_SIZE
    if module is nanodet:
        if w >= h:
            rw, rh = n, max(1, h * n // w)
        else:
            rh, rw = n, max(1, w * n // h)
        top, left = (n - rh) // 2, (n - rw) // 2
        geometry = (top, left, rh, rw)
    else:
        ratio = min(n / w, n / h)
        rw, rh = max(1, int(w * ratio)), max(1, int(h * ratio))
        top = left = 0
        geometry = (rw / w, rh / h)
    nano = module is nanodet
    canvas = np.full((n, n, 3), 0 if nano else 114, dtype=np.uint8)
    canvas[top:top + rh, left:left + rw] = cv2.resize(
        frame, (rw, rh), interpolation=cv2.INTER_AREA if nano else cv2.INTER_LINEAR
    )
    blob = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    if nano:
        blob -= np.asarray(nanodet.MEAN, dtype=np.float32).reshape(1, 3, 1, 1)
        blob /= np.asarray(nanodet.STD, dtype=np.float32).reshape(1, 3, 1, 1)
    return blob, geometry


def old_motion(gray, previous):
    sy, sx = ((n + 31) // 32 for n in gray.shape)
    sample = (
        gray[::sy, ::sx].astype(np.int16) - previous[::sy, ::sx].astype(np.int16)
    ).ravel()
    middle = (sample.size - 1) // 2
    offset = int(np.partition(sample, middle)[middle])
    if offset:
        delta = cv2.subtract(gray, previous, dtype=cv2.CV_16S)
        difference = cv2.absdiff(delta, offset)
    else:
        difference = cv2.absdiff(gray, previous)
    return float(np.count_nonzero(difference > 24) / gray.size), offset


def measure(before, after, count):
    results = [[], []]
    for rep in range(7):
        for i in ((0, 1) if rep % 2 == 0 else (1, 0)):
            fn = (before, after)[i]
            start = time.process_time_ns()
            for _ in range(count):
                fn()
            results[i].append((time.process_time_ns() - start) / count / 1e6)
    return [statistics.median(samples) for samples in results]


def peak(fn):
    tracemalloc.start()
    try:
        fn()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main():
    cv2.setNumThreads(1)
    rng = np.random.default_rng(42)
    for module in (detection, nanodet):
        n = module.INPUT_SIZE
        for h, w in [(720, 1280), (1280, 720), (n * 3 // 4, n)]:
            frame = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)

            def before():
                return old_prepare(frame, module)

            def after():
                return module.prepare_input(frame)

            a, geom_a = before()
            b, geom_b = after()
            np.testing.assert_array_equal(a, b)
            assert geom_a == geom_b
            print("letterbox", n, h, w, measure(before, after, 40), peak(before), peak(after))
    for h, w in [(64, 128), (320, 320), (1080, 1920)]:
        gray = rng.integers(0, 256, (h, w), dtype=np.uint8)
        previous = rng.integers(0, 256, (h, w), dtype=np.uint8)

        def before_motion():
            return old_motion(gray, previous)

        def after_motion():
            return _compensated_motion(gray, previous)

        assert before_motion() == after_motion()
        print("full motion", h, w, measure(before_motion, after_motion, 100),
              peak(before_motion), peak(after_motion))


if __name__ == "__main__":
    main()
