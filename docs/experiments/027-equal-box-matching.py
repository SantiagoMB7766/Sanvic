"""Isolated comparison of the class-level matching block, not full evaluator."""
from collections import deque
from dataclasses import dataclass
import json
import math
import platform
import statistics
import sys
import time
import tracemalloc


@dataclass(frozen=True, slots=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float


def area_parts(w, h):
    w, ew = math.frexp(w)
    h, eh = math.frexp(h)
    return w * h, ew + eh


def box_iou(a, b):
    iw = min(a.x2, b.x2) - max(a.x1, b.x1)
    if iw <= 0:
        return 0.0
    ih = min(a.y2, b.y2) - max(a.y1, b.y1)
    if ih <= 0:
        return 0.0
    sx = max(a.x2, b.x2) - min(a.x1, b.x1)
    sy = max(a.y2, b.y2) - min(a.y1, b.y1)
    intersection = (iw / sx) * (ih / sy)
    if intersection < sys.float_info.min:
        i, ei = area_parts(iw, ih)
        aa, ea = area_parts(a.x2 - a.x1, a.y2 - a.y1)
        ab, eb = area_parts(b.x2 - b.x1, b.y2 - b.y1)
        exponent = max(ea, eb)
        union = (math.ldexp(aa, ea - exponent) + math.ldexp(ab, eb - exponent)
                 - math.ldexp(i, ei - exponent))
        return math.ldexp(i / union, ei - exponent)
    area_a = ((a.x2 - a.x1) / sx) * ((a.y2 - a.y1) / sy)
    area_b = ((b.x2 - b.x1) / sx) * ((b.y2 - b.y1) / sy)
    return intersection / (area_a + area_b - intersection)


def maximum_matching(adjacency):
    left_to_right, right_to_left = {}, {}
    for root, neighbors in enumerate(adjacency):
        if not neighbors:
            continue
        for right in neighbors:
            if right not in right_to_left:
                left_to_right[root] = right
                right_to_left[right] = root
                break
        else:
            right = None
        if right is not None:
            continue
        if len(neighbors) == 1 and right_to_left[neighbors[0]] == -1:
            continue
        parent_right = {}
        queue = deque()
        for right in neighbors:
            owner = right_to_left[right]
            if owner != -1 and right not in parent_right:
                parent_right[right] = root
                queue.append(owner)
        free_right = None
        while queue and free_right is None:
            left = queue.popleft()
            for right in adjacency[left]:
                if right in parent_right:
                    continue
                owner = right_to_left.get(right)
                if owner == -1:
                    continue
                parent_right[right] = left
                if owner is None:
                    free_right = right
                    break
                queue.append(owner)
        if free_right is None:
            for right in parent_right:
                right_to_left[right] = -1
        while free_right is not None:
            left = parent_right[free_right]
            previous = left_to_right.get(left)
            left_to_right[left] = free_right
            right_to_left[free_right] = left
            free_right = previous
    return left_to_right


def before(actual, detected, min_iou):
    tp = 0
    if actual and detected:
        adjacency = []
        for box in actual:
            eligible = [(score, j) for j, candidate in enumerate(detected)
                        if (score := box_iou(box, candidate)) >= min_iou]
            adjacency.append([j for score, j in sorted(eligible, key=lambda x: (-x[0], x[1]))])
        tp = len(maximum_matching(adjacency))
    return tp, len(detected) - tp, len(actual) - tp


def after(actual, detected, min_iou):
    tp = 0
    if actual and detected:
        if actual == detected:
            tp = len(actual)
        else:
            adjacency = []
            for box in actual:
                eligible = [(score, j) for j, candidate in enumerate(detected)
                            if (score := box_iou(box, candidate)) >= min_iou]
                adjacency.append([j for score, j in sorted(eligible, key=lambda x: (-x[0], x[1]))])
            tp = len(maximum_matching(adjacency))
    return tp, len(detected) - tp, len(actual) - tp


def fixtures():
    boxes = [Box(i / 128, 0, (i + .5) / 128, .25) for i in range(64)]
    equal = [Box(b.x1, b.y1, b.x2, b.y2) for b in boxes]
    shifted = [Box(b.x1, .01, b.x2, .26) for b in boxes]
    return {
        'one_equal': (boxes[:1], equal[:1]),
        '64_equal': (boxes, equal),
        '64_reordered': (boxes, equal[::-1]),
        '64_shifted': (boxes, shifted),
        '64_dense_equal': ([Box(0, 0, 1, 1) for _ in boxes], [Box(0, 0, 1, 1) for _ in boxes]),
    }


def main():
    results = {}
    for name, (a, b) in fixtures().items():
        assert before(a, b, .5) == after(a, b, .5)
        calls = 1000 if name == 'one_equal' else 30
        data = {k: {'cpu_ns': [], 'peak_python_bytes': []} for k in ('before', 'after')}
        for i in range(7):
            variants = [('before', before), ('after', after)]
            if i % 2:
                variants.reverse()
            for key, run in variants:
                run(a, b, .5)
                start = time.process_time_ns()
                for _ in range(calls):
                    run(a, b, .5)
                data[key]['cpu_ns'].append((time.process_time_ns()-start)/calls)
                tracemalloc.start()
                run(a, b, .5)
                data[key]['peak_python_bytes'].append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
        for d in data.values():
            d['median_cpu_ns'] = statistics.median(d['cpu_ns'])
            d['median_peak_python_bytes'] = statistics.median(d['peak_python_bytes'])
        results[name] = {'calls': calls, 'counts': before(a,b,.5), **data}
    with open('/proc/cpuinfo') as f:
        cpu = next((line.split(':',1)[1].strip() for line in f if line.startswith('model name')), 'unknown')
    print(json.dumps({'python': platform.python_version(), 'platform': platform.platform(), 'cpu': cpu,
                      'repetitions': 7, 'cases': results}, indent=2))


if __name__ == '__main__':
    main()
