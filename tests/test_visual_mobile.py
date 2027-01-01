"""Decode genuine generated MP4s, compare native ticks and independently decoded pixels."""

from dataclasses import replace
from fractions import Fraction
import hashlib
import json

import cv2
import pytest

from test_offline_visual_roi import camera
from test_visual_crossing_execute import Frame
from test_visual_crossing_lab import BOX, bottle
from test_visual_delivery import Model
from tools.visual_crossing_execute import mobile_profile
from tools.visual_delivery import capture, frame_plan_digest, verify


def mobile(path, hz=90000, *, rotated=False, variable=False):
    av = pytest.importorskip("av")
    ticks = [0, 33, 72, 123, 167, 202] if variable else [0, 40, 80, 120, 160, 200]
    with av.open(str(path), "w", options={"video_track_timescale": str(hz)}) as out:
        track = out.add_stream("mpeg4", rate=25)
        track.cctx.width, track.cctx.height = 240, 180
        track.cctx.pix_fmt = "yuv420p"
        track.cctx.time_base = Fraction(1, 1000)
        if rotated:
            track.set_display_matrix((0, 65536, 0, -65536, 0, 0, 180*65536, 0, 1 << 30))
        for i, t in enumerate(ticks):
            image = cv2.rotate(Frame(4*i, t).pixels, cv2.ROTATE_90_CLOCKWISE)
            f = av.VideoFrame.from_ndarray(image, format="bgr24")
            f.pts, f.time_base = t, Fraction(1, 1000)
            out.mux(track.encode(f))
        out.mux(track.encode())
    return dict(clip="table", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                permitted=lambda: True, seed_box=BOX, grid_size=(240, 180),
                homographies=(camera(),), point_height_mm=0, camera_height_mm=(970., 1030.),
                body_degrees=(16., 18.))


@pytest.mark.parametrize("hz", [600, 15360, 90000])
def test_upright_delivery(tmp_path, hz):
    av = pytest.importorskip("av")
    path = tmp_path / "table.mp4"
    profile = mobile_profile(path, **mobile(path, hz, variable=True))
    options = dict(attempt="a"*64, revision="b"*40, decoder_version=av.__version__)
    seals = []
    data, report = capture(tmp_path, profile, Model([(bottle(i*4),) for i in range(6)]),
                           av.open, witness_sink=seals.append, **options)
    assert verify(data, profile, seals[0])["physical"] == "abstain"
    result = json.loads(data)
    assert report["profile"] == "mobile_dev_v2"
    assert result["header"]["ticks_per_second"] == hz
    assert result["header"]["rotation"] == 0
    with av.open(str(path)) as src:
        frames = list(src.decode(video=0))
        assert len(frames) == len(result["frames"]) == 6
        for f, row in zip(frames, result["frames"], strict=True):
            assert f.pts == row["pts"]
            assert row["ns"] == round(Fraction(f.pts * 10**9, hz))
            assert hashlib.sha256(f.to_ndarray(format="bgr24").tobytes()).hexdigest() == row["pixels"]
    pixels = tuple(r["pixels"] for r in result["frames"])
    assert frame_plan_digest(profile, pixels, **options)
    for altered in (replace(profile, rotation=-90), replace(profile, mobile=False),
                    replace(profile, time_base=Fraction(1, hz+1))):
        with pytest.raises(ValueError):
            verify(data, altered, seals[0])
        with pytest.raises(ValueError):
            frame_plan_digest(altered, pixels, **options)


def test_refuse_transform_wrong_copy_and_revocation(tmp_path):
    path = tmp_path / "table.mp4"
    args = mobile(path, rotated=True)
    with pytest.raises(ValueError, match="upright"):
        mobile_profile(path, **args)
    with pytest.raises(ValueError, match="Unexpected mobile source"):
        mobile_profile(path, **dict(args, expected_sha256="0"*64))
    with pytest.raises(PermissionError):
        mobile_profile(path, **dict(args, permitted=lambda: False))
