"""Generated 90 kHz MP4 tracks, with a different encoder clock from derive."""

from fractions import Fraction
import json

import pytest

from tools.action_annot_pts import derive


def source90(path, ticks):
    av = pytest.importorskip("av")
    with av.open(str(path), "w", options={"video_track_timescale": "90000"}) as media:
        track = media.add_stream("mpeg4", rate=30)
        track.cctx.width, track.cctx.height = 64, 32
        track.cctx.pix_fmt = "yuv420p"
        track.cctx.time_base = Fraction(1, 45000)
        for t in ticks:
            frame = av.VideoFrame(64, 32, "yuv420p")
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            frame.pts, frame.time_base = t // 2, Fraction(1, 45000)
            media.mux(track.encode(frame))
        media.mux(track.encode())
    with av.open(str(path)) as media:
        assert media.streams.video[0].time_base == Fraction(1, 90000)
        assert [f.pts for f in media.decode(video=0)] == ticks
    return av


def test_native_clock_with_variable_intervals_and_nonzero_start(tmp_path):
    original, out = tmp_path / "input.mp4", tmp_path / "out"
    ticks = [0, 9000, 12000, 18006, 21006]
    av = source90(original, ticks)
    before = original.read_bytes()
    derive(original, out, 1, 4)
    with av.open(str(out / "clip.mp4")) as media:
        assert media.streams.video[0].time_base == Fraction(1, 90000)
        assert [f.pts for f in media.decode(video=0)] == [0, 3000, 9006, 12006]
    mapping = json.loads((out / "map.json").read_text())
    assert mapping["pts"] == [str(round(Fraction(t*100000, 9))) for t in ticks[1:]]
    assert original.read_bytes() == before


def test_inexact_offset_never_publishes_a_clip(tmp_path):
    original, out = tmp_path / "input.mp4", tmp_path / "out"
    source90(original, [0, 3000, 6002])
    with pytest.raises(ValueError, match="sin redondeo"):
        derive(original, out, 0, 3)
    assert list(tmp_path.iterdir()) == [original]
