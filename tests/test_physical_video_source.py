"""Synthetic and mock sources only; no physical scenes or evaluation labels."""

import cv2
import numpy as np
import pytest

from tools.physical_video_source import PhysicalVideoSource


SHAPE = (6, 8, 3)
TIMES = (0, 40_000_000, 80_000_000)


class FakeCapture:
    def __init__(self, frames=3, *, open_ok=True, backend='FFMPEG',
                 bad_pts=None, bad_frame=None, raise_read=None, close_error=None):
        self.frames, self.open_ok, self.backend = frames, open_ok, backend
        self.bad_pts, self.bad_frame, self.raise_read = bad_pts, bad_frame, raise_read
        self.close_error = close_error
        self.open_calls = self.read_calls = self.release_calls = 0
        self.opened = False

    def open(self, path, backend):
        assert backend == cv2.CAP_FFMPEG
        self.open_calls += 1
        self.opened = self.open_ok
        return self.open_ok

    def isOpened(self):
        return self.opened

    def getBackendName(self):
        return self.backend

    def read(self):
        assert self.opened
        i = self.read_calls
        self.read_calls += 1
        if i == self.raise_read:
            raise OSError('injected read')
        if i >= self.frames:
            return False, None
        return True, np.zeros((1, 1, 3) if i == self.bad_frame else SHAPE, np.uint8)

    def get(self, prop):
        assert prop == cv2.CAP_PROP_POS_MSEC
        i = self.read_calls-1
        return float('nan') if i == self.bad_pts else i*40.0

    def release(self):
        self.release_calls += 1
        if self.close_error == 'raises':
            raise OSError('injected close')
        if self.close_error != 'still_open':
            self.opened = False


def source(tmp_path, monkeypatch, **kwargs):
    p = tmp_path/'fixture.mp4'
    p.touch()
    cap = FakeCapture(**kwargs)
    monkeypatch.setattr(cv2, 'VideoCapture', lambda: cap)
    return PhysicalVideoSource(p, TIMES, SHAPE), cap


def test_exact_schedule_and_single_terminal_probe(tmp_path, monkeypatch):
    stream, cap = source(tmp_path, monkeypatch)
    with stream:
        assert [ns for ns, _ in stream] == list(TIMES)
        with pytest.raises(StopIteration):
            next(stream)
    report = stream.report()
    assert (cap.open_calls, cap.read_calls, cap.release_calls) == (1, 4, 1)
    assert report['schedule_complete'] and report['source_closed']
    assert report['yielded_frames'] == report['decoded_frames'] == 3
    assert report['omitted_frames'] == 0 and report['max_frame_bytes'] == 144
    assert report['stages']['read']['calls'] == 4
    assert report['stages']['position']['calls'] == 3
    assert report['stages']['release']['calls'] == 1
    assert not report['decoder_eof_certified'] and not report['physical_budget_validated']
    with pytest.raises(RuntimeError, match='reopen'):
        with stream:
            pass


@pytest.mark.parametrize('kwargs, reason', [(dict(frames=2), 'short_or_invalid_read'),
    (dict(frames=4), 'unexpected_tail'), (dict(bad_pts=1), 'invalid_position'),
    (dict(bad_frame=2), 'frame_profile'), (dict(raise_read=3), 'read_failed')])
def test_read_failures_withhold_complete_schedule(tmp_path, monkeypatch, kwargs, reason):
    stream, cap = source(tmp_path, monkeypatch, **kwargs)
    with pytest.raises((ValueError, OSError)):
        with stream:
            list(stream)
    assert cap.open_calls == cap.release_calls == 1
    assert cap.read_calls <= 4
    report = stream.report()
    assert not report['schedule_complete'] and report['source_closed']
    assert report['failure'] == reason
    if kwargs == dict(frames=4):
        assert report['decoded_frames'] == 4 and report['yielded_frames'] == 3
        assert report['omitted_frames'] == 0


@pytest.mark.parametrize('kwargs', [dict(open_ok=False), dict(backend='OTHER')])
def test_open_failure_releases_once(tmp_path, monkeypatch, kwargs):
    stream, cap = source(tmp_path, monkeypatch, **kwargs)
    with pytest.raises(ValueError):
        with stream:
            pass
    assert cap.release_calls == 1 and cap.read_calls == 0
    assert stream.report()['failure'] == 'open_failed'
    assert not stream.report()['schedule_complete']


@pytest.mark.parametrize('close_error', ['raises', 'still_open'])
def test_close_failure_not_reported_as_success(tmp_path, monkeypatch, close_error):
    stream, cap = source(tmp_path, monkeypatch, close_error=close_error)
    with pytest.raises((OSError, RuntimeError)):
        with stream:
            list(stream)
    assert cap.release_calls == 1
    report = stream.report()
    assert report['release_attempted'] and not report['source_closed']
    assert not report['schedule_complete'] and report['failure'] == 'close_failed'


def test_early_close_and_wrong_timestamp(tmp_path, monkeypatch):
    stream, cap = source(tmp_path, monkeypatch)
    with stream:
        next(stream)
        stream.close()
    assert cap.read_calls == cap.release_calls == 1
    assert not stream.report()['schedule_complete']
    stream, cap = source(tmp_path, monkeypatch)
    cap.get = lambda _: 0.001
    with pytest.raises(ValueError, match='position'):
        with stream:
            next(stream)
    assert stream.report()['yielded_frames'] == 0 and cap.release_calls == 1


@pytest.mark.parametrize('times,shape', [((), SHAPE), ((1,), SHAPE), ((0, 0), SHAPE),
    ((0, True), SHAPE), (tuple(range(257)), SHAPE), (TIMES, (720, 1281, 3)),
    (TIMES, (6, 8, 4)), (TIMES, (6, True, 3))])
def test_invalid_profiles_never_construct_capture(tmp_path, monkeypatch, times, shape):
    def forbidden():
        raise AssertionError('No capture on invalid input')

    monkeypatch.setattr(cv2, 'VideoCapture', forbidden)
    with pytest.raises(ValueError):
        PhysicalVideoSource(tmp_path/'missing.mp4', times, shape)


def test_generated_codec_only(tmp_path):
    path = tmp_path/'uniform.mp4'
    writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*'mp4v'), 25, (64, 64))
    try:
        if not writer.isOpened():
            pytest.skip('Local FFmpeg mp4v writer unavailable')
        for value in (32, 96, 160):
            writer.write(np.full((64, 64, 3), value, np.uint8))
    finally:
        writer.release()
    stream = PhysicalVideoSource(path, TIMES, (64, 64, 3))
    means = []
    with stream:
        for timestamp, frame in stream:
            assert timestamp == TIMES[len(means)]
            means.append(float(frame.mean()))
    np.testing.assert_allclose(means, [32, 96, 160], atol=8)
    assert stream.report()['schedule_complete']
    assert stream.report()['stages']['read']['calls'] == 4
    path.unlink()


@pytest.mark.parametrize('stage', ['open', 'read'])
def test_cancelled_native_call_releases_capture(tmp_path, monkeypatch, stage):
    stream, cap = source(tmp_path, monkeypatch)

    def interrupted(*args):
        raise KeyboardInterrupt

    setattr(cap, stage, interrupted)
    with pytest.raises(KeyboardInterrupt):
        with stream:
            next(stream)
    assert cap.release_calls == 1
    assert stream.report()['source_closed']
    assert not stream.report()['schedule_complete']


@pytest.mark.parametrize('where', ['open', 'read', 'body'])
@pytest.mark.parametrize('failure', ['raises', 'still_open'])
def test_double_failure_keeps_original_interrupt(tmp_path, monkeypatch, where, failure):
    stream, cap = source(tmp_path, monkeypatch, close_error=failure)
    primary = KeyboardInterrupt()

    def interrupt(*args):
        if where == "open":
            cap.opened = True  # interrupted after native allocation
        raise primary

    if where != 'body':
        monkeypatch.setattr(cap, where, interrupt)
    with pytest.raises(KeyboardInterrupt) as caught:
        with stream:
            next(stream)
            interrupt()
    assert caught.value is primary
    assert isinstance(caught.value.__cause__, OSError if failure == 'raises' else RuntimeError)
    assert cap.release_calls == 1
    assert stream.report()['failure'] == 'close_failed'
    assert not stream.report()['source_closed']
