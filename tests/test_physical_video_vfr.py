"""Native VFR source regression with generated pixels only."""

from fractions import Fraction
import json
import shutil
import subprocess

import pytest

from tools.physical_video_source import PhysicalVideoSource


@pytest.fixture(params=[(12, 0), (140, 2)], ids=['vfr-no-b', 'vfr-reordered'])
def generated_vfr(request, tmp_path):
    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        pytest.skip('Optional local FFmpeg and ffprobe executables required')
    count, b_frames = request.param
    path = tmp_path / 'generated.mp4'
    subprocess.run([
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin',
        '-f', 'lavfi', '-i', 'testsrc2=size=64x48:rate=24',
        '-vf', 'settb=1/600,setpts=25*N+floor(N/2)',
        '-frames:v', str(count), '-c:v', 'mpeg4', '-bf', str(b_frames),
        '-threads', '1', '-enc_time_base', '1:600', '-fps_mode', 'passthrough',
        '-video_track_timescale', '600', str(path),
    ], check=True, capture_output=True, timeout=30)
    observed = subprocess.run([
        ffprobe, '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=time_base:frame=pts,pict_type',
        '-of', 'json', str(path),
    ], check=True, capture_output=True, timeout=30)
    data = json.loads(observed.stdout)
    assert data['streams'][0]['time_base'] == '1/600'
    ticks = [25*i + i//2 for i in range(count)]
    assert [int(f['pts']) for f in data['frames']] == ticks
    assert any(f['pict_type'] == 'B' for f in data['frames']) == bool(b_frames)
    expected = tuple(round(Fraction(t*10**9, 600)) for t in ticks)
    return path, expected


def test_native_vfr_exact_positions_and_terminal_probe(generated_vfr):
    path, expected = generated_vfr
    source = PhysicalVideoSource(path, expected, (48, 64, 3))
    with source:
        assert tuple(pts for pts, _ in source) == expected
    report = source.report()
    assert report['schedule_complete'] and report['source_closed']
    assert report['decoded_frames'] == report['yielded_frames'] == len(expected)
    assert report['omitted_frames'] == 0
    assert report['stages']['read']['calls'] == len(expected) + 1
    assert report['stages']['release']['calls'] == 1
    assert not report['decoder_eof_certified']
    assert not report['physical_budget_validated']


def test_native_vfr_rejects_nominal_fps(generated_vfr):
    path, expected = generated_vfr
    nominal = tuple(round(Fraction(i*10**9, 24)) for i in range(len(expected)))
    assert nominal[:2] == expected[:2] and nominal[2] != expected[2]
    source = PhysicalVideoSource(path, nominal, (48, 64, 3))
    delivered = []
    with pytest.raises(ValueError, match='Unexpected video position'):
        with source:
            for pts, _ in source:
                delivered.append(pts)
    assert delivered == list(expected[:2])
    report = source.report()
    assert report['failure'] == 'position_mismatch'
    assert report['decoded_frames'] == 3 and report['yielded_frames'] == 2
    assert report['source_closed'] and not report['schedule_complete']
    assert report['stages']['release']['calls'] == 1


def test_native_vfr_rejects_undeclared_tail(generated_vfr):
    path, expected = generated_vfr
    source = PhysicalVideoSource(path, expected[:-1], (48, 64, 3))
    delivered = []
    with pytest.raises(ValueError, match='Unexpected video tail'):
        with source:
            for pts, _ in source:
                delivered.append(pts)
    assert delivered == list(expected[:-1])
    report = source.report()
    assert report['failure'] == 'unexpected_tail'
    assert report['decoded_frames'] == len(expected)
    assert report['yielded_frames'] == len(expected) - 1
    assert report['source_closed'] and not report['schedule_complete']
    assert report['stages']['release']['calls'] == 1
