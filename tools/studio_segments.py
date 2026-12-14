"""Rehearse a single timeline with bounded derivatives; generated inputs only."""

from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.action_annot_pts import derive, inspect_plan, probe


def rehearsal(width: int, height: int, rate: int, count: int, rotated: bool) -> dict:
    """Generate an MP4 and recover every original timestamp without retaining media."""
    import av

    if not (16 <= min(width, height) and max(width, height) <= 640 and
            1 <= count <= 4352 and rate in (5, 24, 25, 30)):
        raise ValueError("Unsupported generated profile")
    unit = Fraction(1, 600)
    with TemporaryDirectory() as work:
        source = Path(work) / "generated.mp4"
        with av.open(str(source), "w", options={"video_track_timescale": "600"}) as media:
            track = media.add_stream("mpeg4", rate=rate)
            track.cctx.width, track.cctx.height = width, height
            track.cctx.pix_fmt = "yuv420p"
            track.cctx.time_base = unit
            if rotated:
                track.set_display_matrix((0, 65536, 0, -65536, 0, 0, height*65536, 0, 1 << 30))
            for i in range(count):
                frame = av.VideoFrame(width, height, "yuv420p")
                for plane in frame.planes:
                    plane.update(bytes([i % 256]) * plane.buffer_size)
                frame.pts, frame.time_base = i * (600 // rate), unit
                media.mux(track.encode(frame))
            media.mux(track.encode())
        digest = sha256(source.read_bytes()).hexdigest()
        plan = inspect_plan(source)
        recovered = []
        for segment in plan["segments"]:
            with TemporaryDirectory(dir=work) as stage:
                dest = Path(stage) / "part"
                derive(source, dest, segment["first"], segment["count"])
                mapping = json.loads((dest / "map.json").read_text())
                derived = dest / "clip.mp4"
                clock = probe(derived, upright=True)
                absolute = [int(segment["first_ns"]) + pts for pts in clock["pts"]]
                size = (height, width) if rotated else (width, height)
                if (mapping["original"] != digest or mapping["first"] != len(recovered)
                        or mapping["sha256"] != sha256(derived.read_bytes()).hexdigest()
                        or absolute != list(map(int, mapping["pts"]))
                        or (clock["width"], clock["height"]) != size):
                    raise ValueError("Inconsistent derivative")
                recovered.extend(absolute)
        if recovered != [round(Fraction(i * 10**9, rate)) for i in range(count)]:
            raise ValueError("Original clock mismatch")
        return plan
