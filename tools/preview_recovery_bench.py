"""Paired, generated-frame benchmark for the local preview recovery kernel."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import platform
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.offline_bottle_tracking import _peak, _rank_maps
from sanvic.temporal import ObservationRef
from tools.visual_live import _PreviewTracker

SIZES = {'240x160': (240, 160), '640x360': (640, 360), '640x480': (640, 480)}


def _reference(tracker, gray, pool):
    """Previous two-worker schedule, using the same sequential refinement."""
    low, high, _, _ = cv2.minMaxLoc(gray)
    if low == high:
        return None, 0., 0.
    if gray.size < 640*360:
        return _peak(gray, tracker._templates, local_maps=tracker._local_maps(gray))
    jobs = [pool.submit(cv2.matchTemplate, gray, patch, cv2.TM_CCOEFF_NORMED)
            for patch in tracker._templates]
    local = list(tracker._local_maps(gray))
    maps = [(job.result(), patch.shape[1], patch.shape[0], 0, 0)
            for job, patch in zip(jobs, tracker._templates)]
    return _rank_maps(maps + local)


def _scene(rng, texture, width, height, index):
    side = 31 + index % 27
    gray = (rng.integers(0, 35, (height, width), dtype=np.uint8)
            if index % 2 else np.zeros((height, width), np.uint8))
    # Include clipped search neighbourhoods at the boundaries, not clipped labels.
    x = int(rng.integers(0, width-side+1)) if index % 5 else width-side
    y = int(rng.integers(0, height-side+1)) if index % 7 else height-side
    gray[y:y+side, x:x+side] = cv2.resize(texture, (side, side))
    duplicate = index % 4 == 0
    if duplicate:
        dx = 0 if x >= width//2 else width-44
        dy = 0 if y >= height//2 else height-44
        gray[dy:dy+44, dx:dx+44] = texture
    return gray, side, duplicate


def _check(expected, observed):
    first, second = expected[0], observed[0]
    if ((first is None) != (second is None)
            or (first is not None and not np.array_equal(first, second))
            or expected[1:] != observed[1:]):
        raise ValueError('Recovery parity failed')


def _measure(call):
    start = perf_counter_ns()
    cpu = process_time_ns()
    result = call()
    return result, {'wall_ns': perf_counter_ns()-start, 'cpu_ns': process_time_ns()-cpu}


def _summary(pairs, arm):
    wall = np.array([row[arm]['wall_ns'] for row in pairs], dtype=float) / 1e6
    cpu = np.array([row[arm]['cpu_ns'] for row in pairs], dtype=float) / 1e6
    return {'wall_p50_ms': float(np.median(wall)), 'wall_p95_ms': float(np.percentile(wall, 95)),
            'cpu_p50_ms': float(np.median(cpu)), 'cpu_p95_ms': float(np.percentile(cpu, 95)),
            'over_80_ms': int(np.count_nonzero(wall > 80))}


def run_case(size, samples, seed):
    """Measure warm recovery only; all samples remain paired and inspectable."""
    if size not in SIZES or type(samples) is not int or not 1 <= samples <= 500:
        raise ValueError('Invalid bounded benchmark size or sample count')
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError('Invalid benchmark seed')
    width, height = SIZES[size]
    rng = np.random.default_rng(seed)
    texture = rng.integers(0, 256, (44, 44), dtype=np.uint8)
    x, y = width//2-22, height//2-22
    initial = np.zeros((height, width), np.uint8)
    initial[y:y+44, x:x+44] = texture
    reference = _PreviewTracker('bench', (x, y, x+44, y+44))
    candidate = _PreviewTracker('bench', (x, y, x+44, y+44))
    previous_threads = cv2.getNumThreads()
    pairs = []
    try:
        cv2.setNumThreads(1)
        for tracker in (reference, candidate):
            if tracker.update(ObservationRef('bench', 0, 0), initial).corners is None:
                raise ValueError('Generated seed was not accepted')
        with ThreadPoolExecutor(2) as pool:
            # Warm both native paths and their worker pools outside measurement.
            _check(_reference(reference, initial, pool), candidate._recover(initial))
            for index in range(samples):
                gray, side, duplicate = _scene(rng, texture, width, height, index)
                original = gray.copy()
                calls = {'reference': lambda: _reference(reference, gray, pool),
                         'candidate': lambda: candidate._recover(gray)}
                order = ('reference', 'candidate') if index % 2 == 0 else ('candidate', 'reference')
                values, row = {}, {'index': index, 'side': side, 'duplicate': duplicate,
                                   'first': order[0]}
                for arm in order:
                    values[arm], row[arm] = _measure(calls[arm])
                    if not np.array_equal(gray, original):
                        raise ValueError('Recovery modified the input frame')
                _check(values['reference'], values['candidate'])
                pairs.append(row)
    finally:
        reference.close()
        candidate.close()
        cv2.setNumThreads(previous_threads)
    return {'size': size, 'seed': seed, 'samples': samples, 'parity': len(pairs),
            'reference': _summary(pairs, 'reference'), 'candidate': _summary(pairs, 'candidate'),
            'pairs': pairs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--size', choices=SIZES, action='append')
    parser.add_argument('--samples', type=int, default=54)
    parser.add_argument('--seed', type=int, default=1722)
    args = parser.parse_args(argv)
    try:
        cases = [run_case(size, args.samples, args.seed) for size in (args.size or ['640x480'])]
    except ValueError as exc:
        parser.error(str(exc))
    report = {'platform': platform.platform(), 'python': platform.python_version(),
              'opencv': cv2.__version__, 'numpy': np.__version__, 'logical_cpus': os.cpu_count(),
              'opencv_threads': 1, 'scope': 'generated warm recovery kernel only', 'cases': cases}
    print(json.dumps(report, allow_nan=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
