import json

import cv2
import numpy as np
import pytest

from tools.preview_recovery_bench import _check, _summary, main, run_case


@pytest.mark.parametrize('size', ['240x160', '640x480'])
def test_paired_recovery_report(size):
    threads = cv2.getNumThreads()
    result = run_case(size, 2, 1722)
    assert cv2.getNumThreads() == threads
    assert result['samples'] == result['parity'] == len(result['pairs']) == 2
    assert [row['first'] for row in result['pairs']] == ['reference', 'candidate']
    assert [row['side'] for row in result['pairs']] == [31, 32]
    assert [row['duplicate'] for row in result['pairs']] == [True, False]
    for arm in ('reference', 'candidate'):
        assert result[arm] == _summary(result['pairs'], arm)
        assert 0 <= result[arm]['over_80_ms'] <= 2
        assert all(row[arm]['wall_ns'] > 0 and row[arm]['cpu_ns'] >= 0
                   for row in result['pairs'])


def test_report_percentiles_and_strict_parity():
    pairs = [{'reference': {'wall_ns': wall*1_000_000, 'cpu_ns': 2*wall*1_000_000}}
             for wall in (40, 80, 120)]
    assert _summary(pairs, 'reference') == {
        'wall_p50_ms': 80., 'wall_p95_ms': 116., 'cpu_p50_ms': 160.,
        'cpu_p95_ms': 232., 'over_80_ms': 1}
    points = np.zeros((4, 2))
    _check((points, 1., .2), (points.copy(), 1., .2))
    _check((None, 0., 0.), (None, 0., 0.))
    with pytest.raises(ValueError, match='parity'):
        _check((points, 1., .2), (points, 1., .21))
    with pytest.raises(ValueError, match='parity'):
        _check((None, 0., 0.), (points, 0., 0.))
    with pytest.raises(ValueError, match='parity'):
        _check((points, 1., .2), (points + 1, 1., .2))


@pytest.mark.parametrize('size,samples,seed', [('bad', 1, 0), ('240x160', 0, 0),
                                              ('240x160', 501, 0), ('240x160', 1, -1),
                                              ('240x160', True, 0)])
def test_reject_invalid_bounds(size, samples, seed):
    with pytest.raises(ValueError):
        run_case(size, samples, seed)


def test_cli_json(capsys):
    assert main(['--size', '240x160', '--samples', '1', '--seed', '997']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['opencv_threads'] == 1
    assert report['cases'][0]['seed'] == 997
    assert report['cases'][0]['parity'] == 1
