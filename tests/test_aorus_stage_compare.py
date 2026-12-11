from copy import deepcopy
import json

import pytest

from tools.aorus_stage_compare import STAGES, compare, main, summarize


def fixture():
    calls = (1, 1, 120, 120, 120, 120, 1)
    wall = (100, 200, 300, 2400, 100, 100, 50)
    cpu = (50, 100, 200, 2000, 50, 50, 25)
    memory = {'method': 'win32_working_set', 'status': 'available',
              'current_resident_bytes': 100, 'peak_resident_bytes': 200}
    return dict(platform='Windows', python='3.12.10', opencv='4.14.0',
                source='generated_png_in_memory', presentation='offscreen_fixture_overlay',
                frames_requested=120, frames=120, frames_omitted=0, source_closed=True,
                physical_budget_validated=False, inference='yolox-s', inferences=120,
                inferences_omitted=0, opencl=False, cpu_clock_resolution_ns=100,
                opencv_threads_requested=1, opencv_threads_effective=1,
                wall_ns=sum(wall)+50, cpu_ns=sum(cpu)+25,
                wall_unattributed_ns=50, cpu_unattributed_ns=25,
                memory_before=deepcopy(memory), memory_after=deepcopy(memory),
                stages={name: {'calls': n, 'wall_ns': {'total': w}, 'cpu_ns': {'total': c}}
                        for name,n,w,c in zip(STAGES,calls,wall,cpu,strict=True)})


def test_reconciled_shares():
    r = summarize(fixture())
    for clock in ('wall_ns', 'cpu_ns'):
        key = clock + '_share_percent'
        assert sum(row[key] for row in r['stages'].values()) + r['residual'][key] == pytest.approx(100)
    assert r['peak_resident_bytes'] == 200 and not r['physical_budget_validated']


def test_compare_changed_threads_only():
    a = fixture()
    b = deepcopy(a)
    b['opencv_threads_requested'] = b['opencv_threads_effective'] = 2
    b['stages']['inference']['wall_ns']['total'] -= 600
    b['wall_ns'] -= 600
    b['memory_after']['peak_resident_bytes'] = 250
    r = compare(a,b,same_host_revision=True)
    assert r['stage_reduction_percent']['inference']['wall_ns'] == 25
    assert r['wall_reduction_percent'] == pytest.approx(600/a['wall_ns']*100)
    assert r['peak_resident_reduction_percent'] == -25


@pytest.mark.parametrize('key,value', [('frames',119), ('source_closed',False),
    ('inferences',119), ('wall_ns',1), ('cpu_unattributed_ns',-1),
    ('physical_budget_validated',True), ('frames_omitted',1), ('frames_requested',True)])
def test_invalid_report(key,value):
    r = fixture()
    r[key] = value
    with pytest.raises(ValueError):
        summarize(r)


@pytest.mark.parametrize('key,value', [('platform','Linux'), ('opencv','other'),
    ('python','other'), ('opencl',True), ('cpu_clock_resolution_ns',200)])
def test_incompatible_profiles(key,value):
    a,b = fixture(),fixture()
    b[key] = value
    with pytest.raises(ValueError,match='Incompatible'):
        compare(a,b,same_host_revision=True)


def test_requires_operator_confirmation():
    with pytest.raises(ValueError,match='Confirm'):
        compare(fixture(),fixture())


def test_unavailable_memory_and_zero_cpu():
    r = fixture()
    r['memory_after']['status'] = 'unavailable'
    r['cpu_ns'] = r['cpu_unattributed_ns'] = 0
    for stage in r['stages'].values():
        stage['cpu_ns']['total'] = 0
    result = compare(fixture(),r,same_host_revision=True)
    assert result['cpu_reduction_percent'] is None
    assert result['peak_resident_reduction_percent'] is None
    assert result['after']['cpu_zero_not_interpretable']


def test_bad_stage_calls_and_memory():
    r = fixture()
    r['stages']['close']['calls'] = 0
    with pytest.raises(ValueError):
        summarize(r)
    r = fixture()
    r['memory_after']['peak_resident_bytes'] = 150
    with pytest.raises(ValueError):
        summarize(r)


def test_no_weights_profile():
    r = fixture()
    r.update(inference='not_run', inferences=0, inferences_omitted=120)
    for name in ('model_load','inference'):
        row = r['stages'][name]
        row['calls'] = 0
        for clock in ('wall_ns','cpu_ns'):
            r[clock] -= row[clock]['total']
            row[clock]['total'] = 0
    assert summarize(r)['stages']['inference']['calls'] == 0


def test_cli_accepts_utf8_bom(tmp_path,capsys):
    p = tmp_path/'report.json'
    p.write_text(json.dumps(fixture()),encoding='utf-8-sig')
    assert main([str(p)]) == 0
    assert json.loads(capsys.readouterr().out)['frames'] == 120
