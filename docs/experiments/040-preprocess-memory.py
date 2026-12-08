"""Compare exact-size preprocessing and private DFL buffer against prior code."""

import statistics
import time
import tracemalloc

import cv2
import numpy as np

from sanvic import detection, nanodet


def old_prepare(frame, module):
    size = module.INPUT_SIZE
    nano = module is nanodet
    canvas = np.full((size, size, 3), 0 if nano else 114, dtype=np.uint8)
    canvas[:] = cv2.resize(
        frame, (size, size),
        interpolation=cv2.INTER_AREA if nano else cv2.INTER_LINEAR,
    )
    blob = cv2.dnn.blobFromImage(canvas, swapRB=True, ddepth=cv2.CV_32F)
    if nano:
        blob -= np.asarray(nanodet.MEAN, dtype=np.float32).reshape(1, 3, 1, 1)
        blob /= np.asarray(nanodet.STD, dtype=np.float32).reshape(1, 3, 1, 1)
    return blob, (0, 0, size, size) if nano else (1.0, 1.0)


def old_distances(logits):
    logits -= logits.max(axis=2, keepdims=True)
    probabilities = np.exp(logits)
    probabilities /= probabilities.sum(axis=2, keepdims=True)
    return probabilities @ np.arange(8, dtype=np.float64)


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
    result = None
    try:
        result = fn()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
        del result


def main():
    cv2.setNumThreads(1)
    rng = np.random.default_rng(40)
    for module in (detection, nanodet):
        n = module.INPUT_SIZE
        frame = rng.integers(0, 256, (n, n, 3), dtype=np.uint8)
        for view in (frame, frame[:, ::-1], np.asfortranarray(frame), frame.copy()):
            before = view.copy()
            old, geometry = old_prepare(view, module)
            new, actual_geometry = module.prepare_input(view)
            np.testing.assert_array_equal(old, new)
            np.testing.assert_array_equal(view, before)
            assert geometry == actual_geometry
        def before():
            return old_prepare(frame, module)

        def after():
            return module.prepare_input(frame)

        print("preprocess", n, measure(before, after, 40), peak(before), peak(after))
    for n in (1, 50, 300, 1000):
        logits = rng.uniform(-10000, 10000, (n, 4, 8))
        def before():
            return old_distances(logits.copy())

        def after():
            return nanodet._distribution_distances(logits.copy())

        np.testing.assert_array_equal(before(), after())
        a, b = logits.copy(), logits.copy()
        print("softmax", n, measure(before, after, 200),
              peak(lambda: old_distances(a)),
              peak(lambda: nanodet._distribution_distances(b)))


if __name__ == "__main__":
    main()
