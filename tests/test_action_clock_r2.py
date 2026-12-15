from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import shutil
import json
import sys
from types import SimpleNamespace
from contextlib import nullcontext

import pytest

from tools import action_annot_pts as clocks
from tools.action_annot_pts import derive, inspect_plan, plan_segments, probe
from tools.action_annotation import check_sources, compile_clip, timeline
from tools.action_dino_import import import_clips
from tools.physical_video_source import PhysicalVideoSource


def test_top27_rejects_denied_or_unpinned_input_before_decoder():
    payload = bytes(4_908_522)
    with pytest.raises(PermissionError):
        clocks.inspect_top27_clock(payload, permitted=lambda _: 1)
    for data in (payload, b"", bytearray(payload)):
        with pytest.raises(ValueError, match="Identidad"):
            clocks.inspect_top27_clock(data, permitted=lambda _: True)


@pytest.fixture
def top27(monkeypatch):
    # No media: substitute both the public seal and decoder for this test.
    payload = bytes(4_908_522)
    seal = sha256(payload).hexdigest()
    unit = Fraction(1, 600)
    track = SimpleNamespace(cctx=SimpleNamespace(width=640, height=480, codec=SimpleNamespace(id=222)),
                            time_base=unit, frames=0)
    frames = [SimpleNamespace(width=640, height=480, pts=i*20, duration=20, time_base=unit,
                              is_corrupt=False, side_data={}, rotation=0, format=SimpleNamespace(name="yuv420p"))
              for i in range(326)]

    class Streams(list):
        video = [track]

    media = SimpleNamespace(streams=Streams([track]), decode=lambda video: iter(frames))
    decoder = SimpleNamespace(open=lambda *a, **k: nullcontext(media), Codec=lambda *a: SimpleNamespace(id=222))
    monkeypatch.setattr(clocks, "_TOP27_SHA256", seal)
    monkeypatch.setattr(clocks, "sys", SimpleNamespace(modules={}))
    monkeypatch.setitem(sys.modules, "av", decoder)
    return payload, media, frames


def test_top27_native_clock_not_fps_or_inclusive_end(top27):
    payload, _, frames = top27
    frames[1].pts = 19
    frames[-1].duration = 9
    seal = sha256(payload).hexdigest()
    clock = clocks.inspect_top27_clock(payload, permitted=lambda key: key == seal)
    assert clock["ticks"] == [f.pts for f in frames]
    assert (clock["unit"], clock["end_tick"]) == ("1/600", 6509)
    assert clock["plan"]["tail"] == ["10833333333", "10848333333"]
    assert [(s["first"], s["count"]) for s in clock["plan"]["segments"]] == [(0, 255), (255, 71)]


@pytest.mark.parametrize("at_eof", [False, True])
def test_top27_no_partial_result_after_withdrawal(top27, at_eof):
    payload, media, frames = top27
    allowed = True

    def decode(video):
        nonlocal allowed
        yield from frames if at_eof else frames[:1]
        allowed = False
        if not at_eof:
            yield frames[1]
            pytest.fail("continued decoding after withdrawal")

    media.decode = decode
    with pytest.raises(PermissionError):
        clocks.inspect_top27_clock(payload, permitted=lambda _: allowed)


@pytest.mark.parametrize("change", [
    lambda m, f: m.streams.append(object()),
    lambda m, f: setattr(m.streams[0].cctx.codec, "id", 1),
    lambda m, f: setattr(f[2], "rotation", 90),
    lambda m, f: setattr(f[2], "pts", f[1].pts),
    lambda m, f: setattr(f[2], "time_base", Fraction(1, 601)),
    lambda m, f: setattr(f[-1], "duration", 0),
    lambda m, f: f.pop(),
    lambda m, f: f.append(f[-1]),
])
def test_top27_rejects_incompatible_original(top27, change):
    payload, media, frames = top27
    change(media, frames)
    with pytest.raises(ValueError):
        clocks.inspect_top27_clock(payload, permitted=lambda _: True)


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


def test_chooses_feasible_first_cut():
    result = plan_segments([1, 3, 6, 7, 8], Fraction(1, 600), 9)
    assert [(s["first"], s["count"]) for s in result["segments"]] == [(0, 2), (2, 3)]


def test_partition_matches_exhaustive_small_agendas():
    ns = Fraction(10**9, 600)

    def has_path(ticks, first=0):
        i = len(ticks)
        return any(
            all(round((t-ticks[first])*ns) == round(t*ns)-round(ticks[first]*ns)
                for t in ticks[first:end])
            and (end == i or (ticks[end]*ns % 2 == 0 and has_path(ticks, end)))
            for end in range(first+1, i+1)
        )

    for size in range(1, 8):
        for ticks in combinations(range(12), size):
            if has_path(ticks):
                result = plan_segments(list(ticks), Fraction(1, 600), ticks[-1]+1)
                assert [i for s in result["segments"] for i in range(
                    s["first"], s["first"] + s["count"])] == list(range(size))
            else:
                with pytest.raises(ValueError, match="partición exacta"):
                    plan_segments(list(ticks), Fraction(1, 600), ticks[-1]+1)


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
    clips = []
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
        name = f"part{n}"
        shutil.copyfile(dest / "clip.mp4", tmp_path / f"{name}.mp4")
        clip = dict(clock, map=mapping, sha256=mapping["sha256"], clip=name,
                    video=f"{name}.mp4", session="s1", group="g1", split="test",
                    edges={}, marks=[[0, len(original_pts)-1, "visible"]])
        clips.append(clip)
        mapped_pts, start_index, _ = timeline(clip)
        assert mapped_pts == original_pts and start_index == segment["first"]
        with PhysicalVideoSource(dest / "clip.mp4", tuple(clock["pts"]), (64, 32, 3)) as reader:
            assert [pts for pts, _ in reader] == clock["pts"]
        assert reader.report()["schedule_complete"]
        recovered.extend(original_pts)
    assert recovered == [round(t*unit*10**9) for t in ticks]
    assert source.read_bytes() == original
    check_sources({"role": "producer", "clips": clips})
    manifest = tmp_path / "input.json"
    manifest.write_text(json.dumps([compile_clip(clip, False) for clip in clips]))
    batch = tmp_path / "batch"
    import_clips(manifest, batch)
    rows = json.loads((batch / "clips.json").read_text())
    assert [row["frames"][0]["edge"] for row in rows] == ["start", "start"]
    assert [f["index"] for row in rows for f in row["frames"]] == list(range(265))
    assert [int(f["pts"]) for row in rows for f in row["frames"]] == recovered
    assert all("target" not in f for row in rows for f in row["frames"])
