import json
import tracemalloc
from dataclasses import asdict, replace

import pytest

from sanvic.offline_action_comparison import compare_action_trials
from tools import action_comparison_bench as bench


@pytest.mark.parametrize('profile', ['uncut', 'mixed'])
@pytest.mark.parametrize('clock', ['small', 'large'])
def test_generated_workload_and_digest(profile, clock):
    args = dict(sessions=8, seed=1722, profile=profile, clock=clock)
    left, right, cuts = bench.make_workload(**args)
    assert (left, right, cuts) == bench.make_workload(**args)
    assert len(left) == len(right) == len(cuts) == 8
    assert all(not right[i].observed and not right[i].predicted for i in (0, 4))
    assert sum(bool(c) for c in cuts.values()) == (4 if profile == 'mixed' else 0)
    assert (left[0].reference[0].span.start_ns > 2**53) == (clock == 'large')
    direct = compare_action_trials(left, right, cuts_by_session=cuts, iou_numerator=1,
                                   iou_denominator=2, max_transition_gap_ns=0)
    assert direct.session_count == 8
    for report in (direct.total.baseline, direct.total.candidate):
        assert report.counts.tp + report.counts.fn == 24
        assert report.reviewed_ns == 8 * 90
    result = bench.run_benchmark(**args, repeats=2)
    assert result['report_sha256'] == bench._digest(asdict(direct))
    assert result['input_sha256'] == bench._input_digest(left, right, cuts)
    assert result['generated'] is True
    assert len(result['timings']) == len(result['peak_python_bytes']) == 2
    assert all(x['wall_ns'] >= 0 and x['cpu_ns'] >= 0 for x in result['timings'])
    assert all(x >= 0 for x in result['peak_python_bytes'])
    assert not tracemalloc.is_tracing()


@pytest.mark.parametrize('key,value', [('sessions', 0), ('sessions', 5001), ('sessions', True),
                                       ('seed', -1), ('seed', 2**32), ('profile', 'real'),
                                       ('clock', 'real'), ('repeats', 0), ('repeats', 11)])
def test_invalid_parameters(key, value):
    args = dict(sessions=2, seed=1722, profile='mixed', clock='small', repeats=1)
    args[key] = value
    with pytest.raises(ValueError):
        bench.run_benchmark(**args)


def test_cli_json(capsys):
    bench.main(['--sessions', '2', '--repeats', '1', '--profile', 'uncut'])
    data = json.loads(capsys.readouterr().out)
    assert data['sessions'] == 2 and data['profile'] == 'uncut'
    assert len(data['report_sha256']) == len(data['input_sha256']) == 64


def test_detect_changed_report(monkeypatch):
    calls = 0

    def unstable(*args, **kwargs):
        nonlocal calls
        calls += 1
        report = compare_action_trials(*args, **kwargs)
        return replace(report, session_count=0) if calls == 3 else report

    monkeypatch.setattr(bench, 'compare_action_trials', unstable)
    with pytest.raises(ValueError, match='report changed'):
        bench.run_benchmark(sessions=2, seed=1, profile='mixed', clock='small', repeats=1)
    assert not tracemalloc.is_tracing()


def test_preserve_existing_trace():
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match='inactive tracemalloc'):
            bench.run_benchmark(sessions=2, seed=1, profile='mixed', clock='small', repeats=1)
        assert tracemalloc.is_tracing()
    finally:
        tracemalloc.stop()


def test_cut_profile_changes_transition_report():
    uncut = bench.run_benchmark(sessions=8, seed=1722, profile='uncut', clock='small', repeats=1)
    mixed = bench.run_benchmark(sessions=8, seed=1722, profile='mixed', clock='small', repeats=1)
    assert uncut['input_sha256'] != mixed['input_sha256']
    assert uncut['report_sha256'] != mixed['report_sha256']
