"""Real generated PyAV padding regression; no private media or model inference."""

from fractions import Fraction
from hashlib import sha256
import json

import numpy as np
import pytest

from tools.action_annot_pts import derive, inspect_plan, probe


def test_rotated_padded_decoder_preserves_pixels_clock_and_exposure(tmp_path, monkeypatch):
    av = pytest.importorskip('av')
    from sanvic import offline_video_orientation as orientation

    source = tmp_path / 'generated.mp4'
    width, height, count = 160, 90, 265
    matrix = (0, 65536, 0, -65536, 0, 0, height*65536, 0, 1 << 30)
    unit = Fraction(1, 600)
    with av.open(str(source), 'w', options={'video_track_timescale': '600'}) as media:
        track = media.add_stream('mpeg4', rate=30)
        track.cctx.width, track.cctx.height = width, height
        track.cctx.pix_fmt = 'yuv420p'
        track.cctx.time_base = unit
        track.set_display_matrix(matrix)
        for i in range(count):
            pixels = ((np.arange(height*width*3).reshape(height, width, 3) + i) % 256).astype(np.uint8)
            frame = av.VideoFrame.from_ndarray(pixels, format='bgr24')
            frame.pts, frame.time_base = i*20, unit
            media.mux(track.encode(frame))
        media.mux(track.encode())
    digest = sha256(source.read_bytes()).hexdigest()
    with av.open(str(source)) as media:
        expected = [frame.to_ndarray(format='bgr24').copy() for frame in media.decode(video=0)]
    called = 0
    original = orientation.orient_bgr

    def checked(pixels, observed):
        nonlocal called
        assert pixels.flags.c_contiguous
        assert np.array_equal(pixels, expected[called])
        result = original(pixels, observed)
        # Independent pixel coordinate oracle for this quarter turn.
        assert np.array_equal(result, expected[called][::-1].transpose(1, 0, 2))
        called += 1
        return result

    monkeypatch.setattr(orientation, 'orient_bgr', checked)
    plan = inspect_plan(source)
    recovered = []
    for i, segment in enumerate(plan['segments']):
        destination = tmp_path / f'derived{i}'
        derive(source, destination, segment['first'], segment['count'])
        mapping = json.loads((destination / 'map.json').read_text())
        clock = probe(destination / 'clip.mp4', upright=True)
        recovered.extend(int(p) for p in mapping['pts'])
        assert (clock['width'], clock['height']) == (height, width)
        assert len(clock['pts']) == segment['count']
        assert [int(mapping['pts'][0])+t for t in clock['pts']] == list(map(int, mapping['pts']))
        assert mapping['first'] == segment['first']
    assert called == count
    assert recovered == [round(Fraction(i*10**9, 30)) for i in range(count)]
    spans = sum(int(s['last_ns'])-int(s['first_ns']) for s in plan['segments'])
    withheld = sum(int(b)-int(a) for a, b in [plan['prefix'], *plan['seams'], plan['tail']])
    assert spans + withheld == round(Fraction(count*10**9, 30))
    assert sha256(source.read_bytes()).hexdigest() == digest
