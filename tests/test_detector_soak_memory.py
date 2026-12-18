import sys

import pytest

from tools import detector_soak_memory as memory


def native():
    return dict(method='getrusage_peak_rss', status='available',
                current_resident_bytes=None, peak_resident_bytes=4096, error_code=None)


def test_linux_rollup_preserves_distinct_peak(monkeypatch, tmp_path):
    path = tmp_path / 'rollup'
    path.write_bytes(b'0000-ffff [rollup]\nRss:       42 kB\nPss:       13 kB\n')
    monkeypatch.setattr(memory, '_LINUX_ROLLUP', path)
    monkeypatch.setattr(memory.sys, 'platform', 'linux')
    original = native()
    result = memory.sample_soak_memory(lambda: original)
    assert result == dict(original, method='smaps_rollup_rss_getrusage_peak',
                          current_resident_bytes=42 * 1024)
    assert original == native()
    assert result['current_resident_bytes'] > result['peak_resident_bytes']


@pytest.mark.parametrize('data', [b'', b'Pss: 42 kB\n', b'Rss: 42 MB\n', b'Rss: -1 kB\n',
                                  b'Rss: 0 kB\n', b'Rss: 42 kB\nRss: 43 kB\n',
                                  b'Rss: 42 kB\nRss: invalid\n', b'Rss: 12345678901234567 kB\n',
                                  b'Rss: 42 kB\n' + b'x' * 16_384])
def test_bad_or_oversized_rollup_keeps_current_unknown(monkeypatch, tmp_path, data):
    path = tmp_path / 'rollup'
    path.write_bytes(data)
    monkeypatch.setattr(memory, '_LINUX_ROLLUP', path)
    monkeypatch.setattr(memory.sys, 'platform', 'linux')
    assert memory.sample_soak_memory(native) == native()


def test_missing_rollup_keeps_native_peak(monkeypatch, tmp_path):
    monkeypatch.setattr(memory, '_LINUX_ROLLUP', tmp_path / 'missing')
    monkeypatch.setattr(memory.sys, 'platform', 'linux')
    assert memory.sample_soak_memory(native) == native()


@pytest.mark.parametrize('host, report', [
    ('darwin', native()),
    ('win32', dict(native(), method='win32_working_set', current_resident_bytes=2048)),
    ('linux', dict(native(), status='unavailable', peak_resident_bytes=None)),
    ('linux', dict(native(), current_resident_bytes=2048)),
])
def test_does_not_replace_other_native_measurements(monkeypatch, host, report):
    def unexpected():
        pytest.fail('must not read Linux rollup')

    monkeypatch.setattr(memory, '_linux_current_rss', unexpected)
    monkeypatch.setattr(memory.sys, 'platform', host)
    assert memory.sample_soak_memory(lambda: report) is report


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux process rollup only')
def test_real_linux_rollup_when_available():
    result = memory.sample_soak_memory(native)
    if result['current_resident_bytes'] is None:
        pytest.skip('kernel rollup not available in this environment')
    assert result['method'] == 'smaps_rollup_rss_getrusage_peak'
    assert result['current_resident_bytes'] > 0
    assert result['current_resident_bytes'] % 1024 == 0
