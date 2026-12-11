import ctypes
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tools import physical_host_preflight as host


def test_native_structure_has_windows_dword_size_and_pointer_sized_counters():
    assert host._MemoryCounters.PeakWorkingSetSize.offset == 8
    assert ctypes.sizeof(host._MemoryCounters) == 8+8*ctypes.sizeof(ctypes.c_size_t)


def windows_api(monkeypatch, *, peak=9_000_000_000, current=7_000_000_000, success=True):
    calls = []

    def get_current():
        return 123

    def read(handle, pointer, size):
        assert handle == 123 and size == ctypes.sizeof(host._MemoryCounters)
        counters = ctypes.cast(pointer, ctypes.POINTER(host._MemoryCounters)).contents
        assert counters.cb == size
        counters.PeakWorkingSetSize, counters.WorkingSetSize = peak, current
        calls.append(True)
        return int(success)

    def dll(name, **options):
        assert name == 'kernel32' and options == dict(use_last_error=True, winmode=0x800)
        return SimpleNamespace(GetCurrentProcess=get_current, K32GetProcessMemoryInfo=read)

    monkeypatch.setattr(host.sys, 'platform', 'win32')
    monkeypatch.setattr(host.ctypes, 'WinDLL', dll, raising=False)
    monkeypatch.setattr(host.ctypes, 'get_last_error', lambda: 5, raising=False)
    return calls


def test_windows_measurement_keeps_bytes_above_32_bits(monkeypatch):
    calls = windows_api(monkeypatch)
    r = host.process_memory()
    assert r['status'] == 'available' and calls == [True]
    assert r['peak_resident_bytes'] == 9_000_000_000
    assert r['current_resident_bytes'] == 7_000_000_000


def test_windows_native_failure_is_missing_measurement_not_zero(monkeypatch):
    windows_api(monkeypatch, success=False)
    r = host.process_memory()
    assert r['status'] == 'unavailable' and r['error_code'] == 5
    assert r['peak_resident_bytes'] is None and r['current_resident_bytes'] is None


@pytest.mark.parametrize('peak,current', [(0, 0), (100, 101)])
def test_inconsistent_windows_counters_are_not_accepted(monkeypatch, peak, current):
    windows_api(monkeypatch, peak=peak, current=current)
    assert host.process_memory()['status'] == 'invalid_native_measurement'


def test_missing_windows_api_fails_explicitly(monkeypatch):
    monkeypatch.setattr(host.sys, 'platform', 'win32')

    def unavailable(*args, **kwargs):
        raise OSError('unavailable')

    monkeypatch.setattr(host.ctypes, 'WinDLL', unavailable, raising=False)
    assert host.process_memory()['peak_resident_bytes'] is None


def test_development_host_memory_is_labelled_separately(monkeypatch):
    monkeypatch.setattr(host.sys, 'platform', 'linux')
    monkeypatch.setattr(host, 'peak_rss_bytes', lambda: 12345)
    r = host.process_memory()
    assert r['method'] == 'getrusage_peak_rss' and r['peak_resident_bytes'] == 12345
    assert r['current_resident_bytes'] is None
    monkeypatch.setattr(host, 'peak_rss_bytes', lambda: None)
    assert host.process_memory()['status'] == 'unavailable'


@pytest.mark.skipif(sys.platform != 'win32', reason='requires native Windows process APIs')
def test_windows_native_memory_api():
    r = host.process_memory()
    assert r['status'] == 'available'
    assert 0 < r['current_resident_bytes'] <= r['peak_resident_bytes']


def test_generated_controls_no_camera_no_connection_or_global_configuration(monkeypatch):
    import socket

    def prohibited(*args, **kwargs):
        raise AssertionError('preflight must not open camera or connection')

    monkeypatch.setattr(host.cv2, 'VideoCapture', prohibited)
    monkeypatch.setattr(socket, 'create_connection', prohibited)
    threads = host.cv2.getNumThreads()
    r = host.run_preflight()
    assert r['functional_checks_passed']
    assert [row['case'] for row in r['cases']] == ['A', 'B', 'C', 'N', 'F']
    assert [row['candidate'] for row in r['cases']] == [True, False, False, False, False]
    assert all(row['source_closed'] for row in r['cases'])
    assert not r['physical_run_executed'] and not r['full_producer_budget_validated']
    assert not r['observed_video_clock'] and r['energy_joules'] is None
    assert r['scope'] == 'generated_geometry_and_offline_pipeline_only'
    assert host.cv2.getNumThreads() == threads


def test_revision_errors_and_dirty_state_are_explicit(monkeypatch):
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        assert kwargs['timeout'] == 3 and kwargs['capture_output'] is True
        if 'rev-parse' in command:
            return SimpleNamespace(returncode=0, stdout='a'*40+'\n')
        if 'ls-files' in command:
            return SimpleNamespace(returncode=0, stdout=b'local-file\n')
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(host.subprocess, 'run', run)
    assert host.checkout_revision() == dict(sha='a'*40, tracked_changes=True, untracked_files=True)
    assert not any('fetch' in command for command in commands)

    def unavailable(*args, **kwargs):
        raise subprocess.TimeoutExpired('git', 3)

    monkeypatch.setattr(host.subprocess, 'run', unavailable)
    assert host.checkout_revision() == dict(sha=None, tracked_changes=None, untracked_files=None)


def report():
    r = host.run_preflight()
    r['revision'] = dict(sha='a'*40, tracked_changes=False, untracked_files=False)
    r['memory_after']['status'] = 'available'
    return r


def test_cli_publishes_new_report_and_refuses_existing_before_work(tmp_path, monkeypatch, capsys):
    r = report()
    monkeypatch.setattr(host, 'run_preflight', lambda: r)
    path = tmp_path / 'host.json'
    assert host.main(['--report', str(path)]) == 0
    assert json.loads(path.read_text()) == json.loads(capsys.readouterr().out)

    def must_not_run():
        raise AssertionError('destination must be checked first')

    monkeypatch.setattr(host, 'run_preflight', must_not_run)
    before = path.read_bytes()
    with pytest.raises(SystemExit) as failure:
        host.main(['--report', str(path)])
    assert failure.value.code == 2 and path.read_bytes() == before


@pytest.mark.parametrize('problem', ['memory', 'revision', 'dirty', 'untracked', 'controls'])
def test_cli_incomplete_is_nonzero_but_preserves_diagnostic(problem, monkeypatch, capsys):
    r = report()
    if problem == 'memory':
        r['memory_after']['status'] = 'unavailable'
    elif problem == 'revision':
        r['revision']['sha'] = None
    elif problem == 'dirty':
        r['revision']['tracked_changes'] = True
    elif problem == 'untracked':
        r['revision']['untracked_files'] = True
    else:
        r['functional_checks_passed'] = False
    monkeypatch.setattr(host, 'run_preflight', lambda: r)
    assert host.main([]) == 2
    assert json.loads(capsys.readouterr().out)['full_producer_budget_validated'] is False


def test_cli_has_no_video_or_activation_argument():
    with pytest.raises(SystemExit) as failure:
        host.main(['--video', 'private.mp4'])
    assert failure.value.code == 2
