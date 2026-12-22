"""Generated-only benchmark of paired offline action evaluation."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import platform
import random
from statistics import median
from time import perf_counter_ns, process_time_ns
import tracemalloc

from sanvic.offline_action_comparison import compare_action_trials
from sanvic.offline_action_evaluation import ActionTrial, PredictedAction, ReferenceAction
from sanvic.temporal import Interval


def _bounded(value: int, low: int, high: int, name: str) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'Invalid {name}: expected integer in [{low}, {high}]')


def make_workload(sessions: int, seed: int, profile: str, clock: str):
    """Keep every original, including omitted candidates and unreviewed alerts."""
    _bounded(sessions, 1, 5000, 'sessions')
    _bounded(seed, 0, 2**32 - 1, 'seed')
    if profile not in ('uncut', 'mixed') or clock not in ('small', 'large'):
        raise ValueError('Invalid workload profile or clock')
    rng = random.Random(seed)
    origin = 0 if clock == 'small' else 2**53 + 17

    def span(a, b):
        return Interval(origin + a, origin + b)

    def prediction(label, a, b):
        return PredictedAction(label, span(a, b), origin + rng.randrange(a, b))

    left, right, cuts = [], [], {}
    for i in range(sessions):
        session, group = f's{i:05}', f'g{i % 7}'
        refs = tuple(ReferenceAction(label, span(a, b))
                     for label, a, b in ((1, 10, 20), (0, 20, 30), (1, 50, 60)))
        reviewed = (span(0, 90),)
        obs_a = (span(0, 40), span(50, 100))
        obs_b = (span(10, 30), span(50, 85)) if i % 4 else ()
        pred_a = tuple(prediction(label, a, b) for label, a, b in
                       ((1, 10, 20), (0, 20, 30), (1, 50, 60), (0, 70, 75), (1, 95, 99))
                       if rng.randrange(4))
        pred_b = tuple(prediction(label, a, b) for label, a, b in
                       ((1, 12, 20), (0, 20, 30), (1, 50, 60), (0, 70, 75))
                       if rng.randrange(3)) if obs_b else ()
        left.append(ActionTrial(session, group, origin + 100, reviewed, obs_a, refs, pred_a))
        right.append(ActionTrial(session, group, origin + 100, reviewed, obs_b, refs, pred_b))
        cuts[session] = (origin + 20, origin + 80) if profile == 'mixed' and i % 2 else ()
    return tuple(left), tuple(right), cuts


def _digest(value) -> str:
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return sha256(data.encode('utf-8')).hexdigest()


def _input_digest(left, right, cuts) -> str:
    return _digest(([asdict(t) for t in left], [asdict(t) for t in right], cuts))


def run_benchmark(*, sessions: int, seed: int, profile: str, clock: str, repeats: int) -> dict:
    """Warm once, time without tracing, then measure allocations separately."""
    _bounded(repeats, 1, 10, 'repeats')
    if tracemalloc.is_tracing():
        raise ValueError('Benchmark requires inactive tracemalloc')
    left, right, cuts = make_workload(sessions, seed, profile, clock)
    input_digest = _input_digest(left, right, cuts)

    def evaluate():
        return compare_action_trials(left, right, cuts_by_session=cuts,
                                     iou_numerator=1, iou_denominator=2, max_transition_gap_ns=0)

    expected = _digest(asdict(evaluate()))

    def check(result):
        if _digest(asdict(result)) != expected:
            raise ValueError('Comparison report changed between runs')

    times, peaks = [], []
    for _ in range(repeats):
        cpu = process_time_ns()
        wall = perf_counter_ns()
        result = evaluate()
        elapsed = perf_counter_ns() - wall
        cpu_elapsed = process_time_ns() - cpu
        times.append(dict(wall_ns=elapsed, cpu_ns=cpu_elapsed))
        check(result)
        del result
    for _ in range(repeats):
        tracemalloc.start()
        try:
            result = evaluate()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        peaks.append(peak)
        check(result)
        del result
    if _input_digest(left, right, cuts) != input_digest:
        raise ValueError('Comparison input changed between runs')
    return dict(schema_version=1, generated=True, sessions=sessions, seed=seed, profile=profile,
                clock=clock, repeats=repeats, python=platform.python_version(),
                system=platform.system(), machine=platform.machine(),
                input_sha256=input_digest, report_sha256=expected, timings=times,
                peak_python_bytes=peaks,
                median_wall_ns=median(t['wall_ns'] for t in times),
                median_cpu_ns=median(t['cpu_ns'] for t in times),
                median_peak_python_bytes=median(peaks))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--sessions', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=1722)
    parser.add_argument('--profile', choices=('uncut', 'mixed'), default='mixed')
    parser.add_argument('--clock', choices=('small', 'large'), default='small')
    parser.add_argument('--repeats', type=int, default=5)
    args = parser.parse_args(argv)
    try:
        result = run_benchmark(**vars(args))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
