from fractions import Fraction
import json

import pytest

from tools.action_annot_pts import derive, inspect_plan, plan_segments, probe
from tools.action_annotation import timeline
from tools.physical_video_source import PhysicalVideoSource


def test_partition_conserves_frames_and_time_without_rounding_tolerance():
    unit = Fraction(1, 600)
    ticks = [3 + 20*i for i in range(600)]
    times = [round(t*unit*10**9) for t in ticks]
    assert round((ticks[257]-ticks[256])*unit*10**9) != times[257]-times[256]
    result = plan_segments(ticks, unit, ticks[-1] + 20)
    segments = result["segments"]
    assert [s["first"] for s in segments] == [0, 255, 510]
    assert [i for s in segments for i in range(s["first"], s["first"] + s["count"])] == list(range(600))
    for segment in segments:
        first = segment["first"]
        for i in range(first, first + segment["count"]):
            assert round((ticks[i]-ticks[first])*unit*10**9) == times[i]-times[first]
    support = sum(int(s["last_ns"])-int(s["first_ns"]) for s in segments)
    withheld = sum(int(b)-int(a) for a, b in result["seams"] + [result["prefix"], result["tail"]])
    assert support + withheld == 20_005_000_000


def test_unrepresentable_first_segment_fails_closed():
    with pytest.raises(ValueError, match="partición exacta"):
        plan_segments([1, 2], Fraction(1, 600), 3)


def test_rotated_mp4_reloaded_on_aligned_boundaries(tmp_path):
    av = pytest.importorskip("av")
    source = tmp_path / "source.mp4"
    unit = Fraction(1, 600)
    matrix = (0, 65536, 0, -65536, 0, 0, 32*65536, 0, 1 << 30)
    ticks = [20*i for i in range(265)]
    with av.open(str(source), "w", options={"video_track_timescale": "600"}) as media:
        track = media.add_stream("mpeg4", rate=30)
        track.cctx.width, track.cctx.height = 64, 32
        track.cctx.pix_fmt = "yuv420p"
        track.cctx.time_base = unit
        track.set_display_matrix(matrix)
        for t in ticks:
            frame = av.VideoFrame(64, 32, "yuv420p")
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            frame.pts, frame.time_base = t, unit
            media.mux(track.encode(frame))
        media.mux(track.encode())

    original = source.read_bytes()
    with pytest.raises(ValueError, match="rebase PTS incompatible"):
        derive(source, tmp_path / "unaligned", 256, 2)
    assert not (tmp_path / "unaligned").exists()
    planned = inspect_plan(source)
    recovered = []
    for n, segment in enumerate(planned["segments"]):
        dest = tmp_path / f"part{n}"
        derive(source, dest, segment["first"], segment["count"])
        clock = probe(dest / "clip.mp4", upright=True)
        mapping = json.loads((dest / "map.json").read_text())
        orientation = json.loads((dest / "orientation.json").read_text())
        assert (clock["width"], clock["height"]) == (32, 64)
        assert orientation["matrix"] == list(matrix)
        original_pts = list(map(int, mapping["pts"]))
        assert [p-original_pts[0] for p in original_pts] == clock["pts"]
        mapped_pts, start_index, _ = timeline(clock | {
            "map": mapping, "sha256": mapping["sha256"], "clip": f"part{n}",
        })
        assert mapped_pts == original_pts and start_index == segment["first"]
        with PhysicalVideoSource(dest / "clip.mp4", tuple(clock["pts"]), (64, 32, 3)) as reader:
            assert [pts for pts, _ in reader] == clock["pts"]
        assert reader.report()["schedule_complete"]
        recovered.extend(original_pts)
    assert recovered == [round(t*unit*10**9) for t in ticks]
    assert source.read_bytes() == original
