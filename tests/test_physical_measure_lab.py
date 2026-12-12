"""Generated matrices only, via stub or local codec. No physical media or labels."""

from dataclasses import replace

import cv2
import numpy as np
import pytest

from sanvic.offline_physical_pipeline import PlaneEvidence
from sanvic.temporal import SessionClock
from tools.physical_measure_lab import _Ledger, measure_physical


class Capture:
    def __init__(self, count, fault):
        self.count, self.fault = count, fault
        self.reads = self.opens = self.releases = 0

    def open(self, path, backend):
        self.opens += 1
        return self.fault != 'open'

    def isOpened(self):
        return not self.releases or self.fault == 'still_open'

    def getBackendName(self):
        return 'FFMPEG'

    def read(self):
        i = self.reads
        self.reads += 1
        if self.fault == 'read' and i == self.count-1:
            raise OSError('private')
        if i >= self.count:
            return False, None
        return True, np.full((60, 100, 3), 32+64*min(i, 2), np.uint8)

    def get(self, prop):
        return 40.*(self.reads-1) + (self.fault == 'pts')

    def release(self):
        self.releases += 1
        if self.fault == 'release':
            raise OSError('private')


def run(path, monkeypatch, instrument, fault='', n=3, provider_error=None):
    cap = Capture(n + (fault == 'tail') - (fault == 'short'), fault)
    if monkeypatch is not None:
        monkeypatch.setattr(cv2, 'VideoCapture', lambda: cap)
    times = tuple(i*40_000_000 for i in range(n))

    def provider(ref, frame):
        if provider_error is not None:
            raise provider_error
        if frame.flags.writeable:
            raise RuntimeError('writable')
        if fault == 'provider' and ref.frame_index == n-1:
            raise ValueError('private')
        if fault == 'missing':
            return None
        x = 70-20*(int(frame[0, 0, 0])//64)
        return PlaneEvidence((x-5, 20, x-4.9, 21), (x+5, 20, x+5.1, 21),
                             fault != 'support', fault != 'footprint', fault != 'gap')

    report = measure_physical(
        path, SessionClock('lab', 'pipeline', 'video_position', 'reported', 40_000_000),
        expected_ns=times, frame_shape=(60, 100, 3),
        geometry=dict(hue=(100, 130), saturation_min=80, value_min=40, min_area=30,
                      max_area=300, boundary_x=50, scale_px=100, padding_px=1),
        calibration=dict(corners=((10, 5), (90, 5), (90, 55), (10, 55)),
                         corner_errors=((1/1024, 1/1024),)*4, width_mm=160,
                         width_error_mm=160 if fault == 'calibration' else 1/1024,
                         domain=(0, 0, 100, 60), other_error_mm=.25),
        calibration_verified=fault != 'unverified', calibration_id='calibration',
        scale_mm=100, provider=provider, margin=.08, max_gap_ns=80_000_000,
        max_crossing_ns=200_000_000, max_step_px=32, min_area_ratio=.75,
        close_reason='cancelled' if fault == 'cancel' else 'source_closed',
        instrument=instrument)
    if monkeypatch is None:
        return report
    assert cap.opens == cap.releases == int(n <= 256 and fault != 'calibration')
    assert cap.reads <= n+1
    assert 'private' not in repr(report)
    return report


def semantic(r):
    # Durations vary, but every diagnostic and physical decision must agree.
    image = r.result.image if r.result else None
    if image:
        image = replace(image, rows=tuple(replace(x, duration_ns=0) for x in image.rows))
    return (r.failure, r.certificate, r.coefficient_error_mm,
            {k: v for k, v in (r.source or {}).items() if k != 'stages'},
            replace(r.result, image=image) if r.result else None)


@pytest.mark.parametrize('fault,n', [
    ('', 3), ('', 1), ('', 256), ('', 257), ('tail', 3), ('short', 3),
    ('read', 3), ('open', 3), ('pts', 3), ('release', 3), ('still_open', 3),
    ('provider', 3), ('missing', 3), ('unverified', 3), ('calibration', 3),
    ('footprint', 3), ('support', 3), ('gap', 3), ('cancel', 3), ('provider', 5),
])
def test_parity_and_exclusive_budget(tmp_path, monkeypatch, fault, n):
    path = tmp_path/'stub.mp4'
    path.touch()
    plain = run(path, monkeypatch, False, fault, n)
    r = run(path, monkeypatch, True, fault, n)
    assert semantic(plain) == semantic(r)
    assert plain.timing['exclusive'] is None
    stages = r.timing['exclusive']
    for clock in ('wall_ns', 'cpu_ns'):
        assert sum(s[clock] for s in stages.values()) == r.timing[clock]
        assert all(s[clock] >= 0 for s in stages.values())
    if fault == 'calibration' or n > 256:
        assert r.result is r.source is None and r.failure == 'ValueError'
        return
    assert r.certificate.upper_mm <= r.coefficient_error_mm
    assert stages['close']['calls'] == 1
    assert 0 <= r.timing['after_last_source_call_ns'] <= r.timing['through_close_ns']
    assert r.timing['through_close_ns'] <= r.timing['wall_ns']
    assert not r.source['physical_budget_validated']
    if fault == 'open':
        assert r.result is None and r.failure == 'ValueError'
        return
    assert r.result is not None
    if not fault and n >= 3:
        assert r.result.physical.candidate.direction == -1
        assert stages['source']['calls'] == n+1
        assert stages['provider']['calls'] == stages['projection']['calls'] == n
    else:
        assert r.result.physical.candidate is None
    if fault == 'cancel':
        assert r.result.physical.reason == 'cancelled'
    if fault in ('gap', 'missing', 'unverified', 'support', 'footprint'):
        assert r.result.physical.abstentions == n
    if fault in ('release', 'still_open'):
        assert r.source['failure'] == 'close_failed'


def test_exclusive_clocks_unwind_on_failure(monkeypatch):
    from tools import physical_measure_lab as lab
    ticks = iter([0, 1, 3, 10, 14, 17])
    monkeypatch.setattr(lab, 'perf_counter_ns', lambda: next(ticks))
    monkeypatch.setattr(lab, 'process_time_ns', lambda: 0)
    ledger = _Ledger()
    with pytest.raises(OSError):
        with ledger.stage('diagnostic'):
            with ledger.stage('provider'):
                raise OSError()
    ledger.switch('residual')
    assert ledger.totals['provider']['wall_ns'] == 7
    assert ledger.totals['diagnostic']['wall_ns'] == 6
    assert ledger.totals['residual']['wall_ns'] == 4
    assert all(v['cpu_ns'] == 0 for v in ledger.totals.values())


def test_uniform_codec_parity(tmp_path):
    path = tmp_path/'uniform.mp4'
    writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*'mp4v'),
                             25, (100, 60))
    try:
        if not writer.isOpened():
            pytest.skip('Local FFmpeg mp4v writer unavailable')
        for value in (32, 96, 160):
            writer.write(np.full((60, 100, 3), value, np.uint8))
    finally:
        writer.release()
    plain = run(path, None, False)
    timed = run(path, None, True)
    assert semantic(plain) == semantic(timed)
    assert timed.source['schedule_complete']
    assert timed.source['stages']['read']['calls'] == 4
    assert timed.result.physical.candidate.direction == -1


@pytest.mark.parametrize('instrument', [True, False])
def test_interrupt_propagates_after_release(tmp_path, monkeypatch, instrument):
    path = tmp_path/'stub.mp4'
    path.touch()
    calls = []

    def interrupt(self):
        calls.append(self)
        raise KeyboardInterrupt

    monkeypatch.setattr(Capture, 'read', interrupt)
    with pytest.raises(KeyboardInterrupt):
        run(path, monkeypatch, instrument)
    assert len(calls) == 1 and calls[0].releases == 1


@pytest.mark.parametrize('instrument', [False, True])
@pytest.mark.parametrize('where', ['open', 'read', 'provider', 'diagnostic'])
@pytest.mark.parametrize('kind', [KeyboardInterrupt, SystemExit])
def test_interrupt_and_broken_release(tmp_path, monkeypatch, instrument, where, kind):
    import sanvic.offline_physical_replay as replay

    path = tmp_path/'stub.mp4'
    path.touch()
    primary = kind()
    calls = []
    release = Capture.release

    def broken_release(self):
        calls.append(self)
        release(self)

    def interrupt(*args, **kwargs):
        raise primary

    monkeypatch.setattr(Capture, 'release', broken_release)
    if where == 'diagnostic':
        monkeypatch.setattr(replay, 'project_color', interrupt)
    elif where != 'provider':
        monkeypatch.setattr(Capture, where, interrupt)
    with pytest.raises(kind) as caught:
        run(path, monkeypatch, instrument, 'release',
            provider_error=primary if where == 'provider' else None)
    assert caught.value is primary and isinstance(caught.value.__cause__, OSError)
    assert len(calls) == 1 and calls[0].releases == 1
