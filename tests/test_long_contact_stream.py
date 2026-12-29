"""Generated frames and separately scripted contact witnesses."""

import numpy as np
import pytest

from sanvic.offline_plane_projection import PlaneProjection
from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_tracking_lab import (
    ContactWitness, compose_contact_tracks_lab, run_tracking_lab, stream_contact_lab,
)

STEP = 40_000_000
CLOCK = SessionClock("lab", "generated", "video_position", "reported", STEP)
BOX = (50, 40, 90, 70)
PROJECTION = PlaneProjection((1, 0, -50, 0, 0, 1), (0, 0, 100, 100), 0)


def frames(count, *, lost=None):
    image = np.full((120, 180), 80, np.uint8)
    image[40:70, 50:90] = np.random.default_rng(16).integers(0, 256, (30, 40), np.uint8)
    for i in range(count):
        yield ObservationRef("generated", i*STEP, i), None if i == lost else image


def witness(track):
    i = track.ref.frame_index
    center = (20, 50, 80)[min(i, 2)]
    points = tuple((x, 20, x, 20) for x in (center-10, center+10))
    return ContactWitness(track.ref, points, True, True, True)


def config(count, **kwargs):
    times = tuple(i*STEP for i in range(count))
    return dict(expected_blocks=tuple(times[i:i+256] for i in range(0, count, 256)),
                provider=witness, projection=PROJECTION, diameter_upper_mm=20,
                calibration_verified=True, calibration_id="fixture", scale_mm=50,
                margin=.08, max_crossing_ns=2_000_000_000, close_reason="source_closed") | kwargs


@pytest.mark.parametrize("lost", [None, 1, 3, 256])
def test_one_pass_matches_retained_track_composition(lost):
    opts = config(258)
    report = run_tracking_lab(CLOCK, frames(258, lost=lost), seed_box=BOX,
                              expected_blocks=opts["expected_blocks"])
    expected = compose_contact_tracks_lab(CLOCK, report.tracks, max_gap_ns=80_000_000, **opts)
    result = stream_contact_lab(CLOCK, frames(258, lost=lost), seed_box=BOX, **opts)
    assert result == expected
    assert (result.candidate is not None) == (lost is None)


@pytest.mark.parametrize("mode", ["tail", "failed", "short", "provider", "uncalibrated"])
def test_failures_withhold_early_crossing_and_close(mode):
    closed, calls = [], []

    def source():
        try:
            yield from frames({"tail": 6, "short": 4}.get(mode, 5))
            if mode == "failed":
                raise OSError
        finally:
            closed.append(True)

    def provide(track):
        calls.append(track.ref.frame_index)
        if mode == "provider" and len(calls) == 5:
            raise ValueError
        return witness(track)

    opts = config(5, provider=provide, calibration_verified=mode != "uncalibrated")
    result = stream_contact_lab(CLOCK, source(), seed_box=BOX, **opts)
    assert result.candidate is None and closed == [True]
    assert result.complete == (mode == "uncalibrated")
    assert calls == list(range({"uncalibrated": 0, "short": 4}.get(mode, 5)))


def test_long_clock_without_visual_support_never_calls_provider():
    def missing():
        for i in range(4550):
            yield ObservationRef("generated", i*STEP, i), None

    def unexpected(track):
        pytest.fail("No visual support")

    result = stream_contact_lab(CLOCK, missing(), seed_box=BOX, **config(4550, provider=unexpected))
    assert result.complete and result.observations == result.abstentions == 4550
    assert result.candidate is None and not result.verified_coverage
