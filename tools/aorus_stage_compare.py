"""Summarize and compare completed #254 generated-fixture reports offline."""

import argparse
import json
from pathlib import Path


STAGES = ('prepare', 'model_load', 'capture_decode', 'inference',
          'contours', 'presentation', 'close')
PROFILE = ('platform', 'python', 'opencv', 'source', 'presentation',
           'frames_requested', 'inference', 'opencl', 'cpu_clock_resolution_ns')


def _integer(value):
    if type(value) is not int or value < 0:
        raise ValueError('Expected nonnegative integer')
    return value


def _reduction(before, after):
    return None if before == 0 else 100 * (before - after) / before


def _memory(record):
    if record['status'] != 'available':
        return None
    peak = _integer(record['peak_resident_bytes'])
    current = record['current_resident_bytes']
    if peak == 0 or (current is not None and not 0 < _integer(current) <= peak):
        raise ValueError('Invalid resident memory')
    return peak


def summarize(report):
    """Reject incomplete or inconsistent measurements, never certify a scene."""
    frames = _integer(report['frames_requested'])
    if (not 1 <= frames <= 256 or _integer(report['frames']) != frames
            or _integer(report['frames_omitted']) != 0
            or report['source_closed'] is not True
            or report['source'] != 'generated_png_in_memory'
            or report['presentation'] != 'offscreen_fixture_overlay'
            or report['physical_budget_validated'] is not False):
        raise ValueError('Expected completed generated-fixture report')
    model = report['inference']
    if model not in ('yolox-s', 'not_run'):
        raise ValueError('Unknown inference profile')
    neural = frames if model == 'yolox-s' else 0
    if (_integer(report['inferences']) != neural
            or _integer(report['inferences_omitted']) != frames - neural):
        raise ValueError('Inconsistent inference counts')
    proposals = _integer(report['detector_proposals'])
    polygons = _integer(report['fixture_polygons'])
    if polygons > frames or (neural == 0 and proposals != 0):
        raise ValueError('Inconsistent output counts')
    calls = (1, int(neural > 0), frames, neural, frames, frames, 1)
    if set(report['stages']) != set(STAGES):
        raise ValueError('Unexpected stages')
    totals = {clock: _integer(report[clock]) for clock in ('wall_ns', 'cpu_ns')}
    if totals['wall_ns'] == 0:
        raise ValueError('Wall clock has no elapsed time')
    stages = {}
    for name, count in zip(STAGES, calls, strict=True):
        stage = report['stages'][name]
        if _integer(stage['calls']) != count:
            raise ValueError('Inconsistent stage calls')
        row = {'calls': count}
        for clock, total in totals.items():
            value = _integer(stage[clock]['total'])
            if count == 0 and value != 0:
                raise ValueError('Time attributed to uncalled stage')
            row[clock] = value
            row[clock + '_share_percent'] = 100 * value / total if total else None
        row['mean_wall_ns'] = row['wall_ns'] / count if count else None
        row['cpu_zero_not_interpretable'] = count > 0 and row['cpu_ns'] == 0
        stages[name] = row
    residual = {}
    for clock, total in totals.items():
        value = _integer(report[clock.removesuffix('_ns') + '_unattributed_ns'])
        if total != value + sum(row[clock] for row in stages.values()):
            raise ValueError('Stage times do not reconcile')
        residual[clock] = value
        residual[clock + '_share_percent'] = 100 * value / total if total else None
    before, after = report['memory_before'], report['memory_after']
    if before['method'] != after['method']:
        raise ValueError('Memory method changed during run')
    peak_before, peak_after = _memory(before), _memory(after)
    if peak_before is not None and peak_after is not None and peak_after < peak_before:
        raise ValueError('Process lifetime peak decreased')
    return {'frames': frames, 'frames_omitted': 0, 'inferences': neural,
            'inferences_omitted': frames - neural,
            'detector_proposals': proposals, 'fixture_polygons': polygons,
            'frames_per_second': frames * 1_000_000_000 / totals['wall_ns'],
            'inferences_per_second': neural * 1_000_000_000 / totals['wall_ns'],
            'threads_requested': report['opencv_threads_requested'],
            'threads_effective': report['opencv_threads_effective'],
            'totals_ns': totals, 'stages': stages, 'residual': residual,
            'cpu_clock_resolution_ns': report['cpu_clock_resolution_ns'],
            'cpu_zero_not_interpretable': totals['cpu_ns'] == 0,
            'peak_resident_bytes': peak_after, 'memory_method': after['method'],
            'physical_budget_validated': False, 'energy': None}


def compare(before, after, *, same_host_revision=False):
    """Compare distinct runs only with operator-confirmed equivalent provenance."""
    if same_host_revision is not True:
        raise ValueError('Confirm same host, revision, dependencies and model bytes')
    a, b = summarize(before), summarize(after)
    if any(before[key] != after[key] for key in PROFILE):
        raise ValueError('Incompatible measurement profiles')
    if a['memory_method'] != b['memory_method']:
        raise ValueError('Incompatible resident memory methods')
    delta = {}
    for name in STAGES:
        delta[name] = {clock: _reduction(a['stages'][name][clock], b['stages'][name][clock])
                       if clock != 'cpu_ns' or (a['stages'][name][clock] and b['stages'][name][clock])
                       else None for clock in ('wall_ns', 'cpu_ns')}
    memory_a, memory_b = a['peak_resident_bytes'], b['peak_resident_bytes']
    return {'before': a, 'after': b, 'stage_reduction_percent': delta,
            'output_counts_match': all(a[key] == b[key] for key in
                                       ('detector_proposals', 'fixture_polygons')),
            'wall_reduction_percent': _reduction(a['totals_ns']['wall_ns'], b['totals_ns']['wall_ns']),
            'cpu_reduction_percent': _reduction(a['totals_ns']['cpu_ns'], b['totals_ns']['cpu_ns'])
            if a['totals_ns']['cpu_ns'] and b['totals_ns']['cpu_ns'] else None,
            'peak_resident_reduction_percent': _reduction(memory_a, memory_b)
            if memory_a is not None and memory_b is not None else None,
            'single_run_comparison': True, 'physical_budget_validated': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path, nargs='?')
    parser.add_argument('--same-host-revision', action='store_true',
                        help='Confirm same host, revision, dependencies and model bytes')
    args = parser.parse_args(argv)
    try:
        before = json.loads(args.before.read_text(encoding='utf-8-sig'))
        result = (summarize(before) if args.after is None else
                  compare(before, json.loads(args.after.read_text(encoding='utf-8-sig')),
                          same_host_revision=args.same_host_revision))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as error:
        parser.error(str(error))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
