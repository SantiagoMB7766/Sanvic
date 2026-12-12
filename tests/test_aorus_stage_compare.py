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
                inferences_omitted=0, detector_proposals=0, fixture_polygons=120,
                opencl=False, cpu_clock_resolution_ns=100,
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
    result = summarize(r)
    assert result['stages']['inference']['calls'] == 0
    assert result['stages']['inference']['mean_wall_ns'] is None
    assert not result['stages']['inference']['cpu_zero_not_interpretable']
    assert result['inferences_per_second'] == 0
    assert result['inferences_omitted'] == 120
    r['detector_proposals'] = 1
    with pytest.raises(ValueError, match='output counts'):
        summarize(r)


def test_cli_accepts_utf8_bom(tmp_path,capsys):
    p = tmp_path/'report.json'
    p.write_text(json.dumps(fixture()),encoding='utf-8-sig')
    assert main([str(p)]) == 0
    assert json.loads(capsys.readouterr().out)['frames'] == 120


def test_native_aorus_report_aggregates():
    # Aggregate timings supplied by the founder, not a physical scene.
    r = fixture()
    r.update(wall_ns=57_296_108_900, cpu_ns=56_203_125_000,
             wall_unattributed_ns=2_925_400, cpu_unattributed_ns=0,
             cpu_clock_resolution_ns=100.0)
    wall = (12_133_300, 106_379_400, 54_434_000, 56_420_401_000,
            645_827_200, 23_577_000, 30_431_600)
    cpu = (0, 62_500_000, 78_125_000, 55_453_125_000, 593_750_000, 0, 15_625_000)
    for name, w, c in zip(STAGES, wall, cpu, strict=True):
        r['stages'][name]['wall_ns']['total'] = w
        r['stages'][name]['cpu_ns']['total'] = c
    r['memory_before'].update(current_resident_bytes=40_247_296, peak_resident_bytes=40_611_840)
    r['memory_after'].update(current_resident_bytes=48_893_952, peak_resident_bytes=312_500_224)
    result = summarize(r)
    assert result['frames_per_second'] == pytest.approx(2.09438, abs=0.00001)
    assert result['inferences_per_second'] == result['frames_per_second']
    assert result['detector_proposals'] == 0 and result['fixture_polygons'] == 120
    assert result['stages']['inference']['wall_ns_share_percent'] == pytest.approx(98.47161, abs=0.0001)
    assert result['stages']['inference']['mean_wall_ns'] == pytest.approx(470_170_008.333)
    assert result['stages']['prepare']['cpu_zero_not_interpretable']
    assert result['stages']['presentation']['cpu_zero_not_interpretable']
    assert not result['stages']['inference']['cpu_zero_not_interpretable']
    assert result['peak_resident_bytes'] == 312_500_224
    assert not result['physical_budget_validated']
    assert result['energy'] is None


@pytest.mark.parametrize('key, value', [('detector_proposals', -1),
                                        ('fixture_polygons', 121),
                                        ('fixture_polygons', True)])
def test_invalid_output_counts(key, value):
    r = fixture()
    r[key] = value
    with pytest.raises(ValueError):
        summarize(r)


def test_compare_surfaces_output_count_difference():
    a, b = fixture(), fixture()
    assert compare(a, b, same_host_revision=True)['output_counts_match']
    b['detector_proposals'] = 1
    assert not compare(a, b, same_host_revision=True)['output_counts_match']
