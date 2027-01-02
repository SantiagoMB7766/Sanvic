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


def mobile(path, hz=90000, *, rotated=False, variable=False, gap=False, draw=None):
    av = pytest.importorskip("av")
    ticks = [0, 33, 72, 123, 167, 202] if variable else [0, 40, 80, 120, 160, 200]
    if gap:
        ticks = [0, 40, 120, 210, 250, 290]
    with av.open(str(path), "w", options={"video_track_timescale": str(hz)}) as out:
        track = out.add_stream("mpeg4", rate=25)
        track.cctx.width, track.cctx.height = 240, 180
        track.cctx.pix_fmt = "yuv420p"
        track.cctx.time_base = Fraction(1, 1000)
        if rotated:
            track.set_display_matrix((0, 65536, 0, -65536, 0, 0, 180*65536, 0, 1 << 30))
        for i, t in enumerate(ticks):
            image = cv2.rotate(Frame(4*i, t).pixels, cv2.ROTATE_90_CLOCKWISE)
            if draw is not None:
                draw(image, i)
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


def test_probe_before_geometry_and_recheck(tmp_path):
    from tools.visual_crossing_execute import probe_mobile_source

    path = tmp_path / "table.mp4"
    args = mobile(path, variable=True)
    probe_args = {k: args[k] for k in ("expected_sha256", "permitted")}
    source = probe_mobile_source(path, **probe_args)
    profile = mobile_profile(path, **args)
    assert source.native_pts == profile.native_pts
    assert source.expected_ns == profile.expected_ns
    assert source.coded_size == profile.coded_size
    assert source.time_base == profile.time_base
    assert source.sha256 == profile.sha256
    with pytest.raises(PermissionError):
        probe_mobile_source(path, **dict(probe_args, permitted=lambda: False))
    with pytest.raises(PermissionError):
        mobile_profile(path, **dict(args, permitted=lambda: False))
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="Unexpected mobile source"):
        mobile_profile(path, **args)


@pytest.mark.parametrize("ticks", [(0, 0), (1, 0), (-1, 2), (0, 31_000_000_000)])
def test_mobile_probe_clock_rejects_bad_agenda(ticks):
    from tools.visual_crossing_execute import _mobile_clock_hz

    with pytest.raises(ValueError, match="Invalid mobile clock"):
        _mobile_clock_hz((240, 180), ticks, tuple(t-ticks[0] for t in ticks), Fraction(1, 10**9))


def test_probe_gaps_exact_ticks_and_seal(tmp_path):
    from tools.visual_crossing_execute import probe_mobile_source

    path = tmp_path / "table.mp4"
    args = mobile(path, 15360, variable=True)
    source = probe_mobile_source(path, expected_sha256=args["expected_sha256"],
                                 permitted=args["permitted"])
    ticks = source.native_pts
    assert len(ticks) == 6
    assert source.gaps(max_interval_ns=45_000_000) == ((ticks[2], ticks[3]),)
    # First interval ends at a fractional ns. Compare to its floor and ceiling.
    limit = (ticks[1] - ticks[0]) * 10**9 // 15360
    assert ticks[:2] in source.gaps(max_interval_ns=limit)
    assert ticks[:2] not in source.gaps(max_interval_ns=limit+1)
    for invalid in (False, True, 0, -1, 0.1, None):
        with pytest.raises(ValueError):
            source.gaps(max_interval_ns=invalid)
    profile = mobile_profile(path, **args)
    expected = json.dumps([list(ticks), "1/15360", [240, 180], 0]).encode()
    assert profile.archive_hashes[0] == hashlib.sha256(expected).hexdigest()


def test_probe_revocation_during_decode(tmp_path, monkeypatch):
    from tools import visual_crossing_execute as execute

    path = tmp_path / "table.mp4"
    args = mobile(path)
    seen = []
    monkeypatch.setattr(execute, "_upright", lambda frame: seen.append(frame.pts))
    with pytest.raises(PermissionError):
        execute.probe_mobile_source(path, expected_sha256=args["expected_sha256"],
                                    permitted=lambda: not seen)
    assert seen == [0]


@pytest.mark.parametrize("missing", [False, True])
def test_verified_mobile_coverage(tmp_path, missing):
    av = pytest.importorskip("av")
    from tools.visual_delivery import mobile_coverage

    path = tmp_path / "table.mp4"
    profile = mobile_profile(path, **mobile(path, gap=True))
    seals = []
    model = Model([()] if missing else [(bottle(i*4),) for i in range(6)])
    data, _ = capture(tmp_path, profile, model, av.open, witness_sink=seals.append,
                      attempt="a"*64, revision="b"*40, decoder_version=av.__version__)
    witness, = seals
    report = mobile_coverage(data, profile, witness, permitted=lambda: True)
    assert report["frames"] == 6 and report["physical"] == "abstain"
    assert report["calls"] == model.calls == (1 if missing else 6)
    assert report["empty_pts"] == ((0,) if missing else ())
    assert report["skipped_pts"] == (profile.native_pts[1:] if missing else ())
    assert sum(report["ticks"].values()) == report["span_ticks"] == 26100
    assert report["ticks"]["clock_gap"] == 8100
    assert [(a, b) for a, b, _ in report["intervals"]] == list(
        zip(profile.native_pts, profile.native_pts[1:]))
    assert report["intervals"][2] == (10800, 18900, "clock_gap")
    if missing:
        assert report["ticks"]["baseline_only"] == 18000
    else:
        assert report["ticks"]["both"] == 18000
    with pytest.raises(ValueError):
        mobile_coverage(data, profile, replace(witness, native="0"*64), permitted=lambda: True)
    grants = iter([True, True, False])
    with pytest.raises(PermissionError):
        mobile_coverage(data, profile, witness, permitted=lambda: next(grants))
