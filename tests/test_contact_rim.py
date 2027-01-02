"""Generated image measurements at different depths, without physical claims."""
from dataclasses import replace
from math import cos, hypot, radians, sin
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from sanvic.temporal import ObservationRef, SessionClock
from tools.contact_gap import Vertical, gap_bounds
from tools.contact_rim import RimPlan, RimView, bind_rim, rim_ordinate
from tools.contact_transition_lab import Profile


def view():
    return RimView(0, 1, (20, 20, 220, 180),
                   Vertical((160000,)*2, (60000,)*2, (-140000,)*2, (85000,)*2),
                   2000, 0, None, False, False)


@pytest.mark.parametrize("angle", [0, 20, 45, 70, 90, 130, 170])
def test_native_ordinate_rotated_with_offset(angle):
    frame = np.zeros((200, 240, 3), np.uint8)
    cv2.ellipse(frame, (120, 100), (38, 17), angle, 0, 360, (240,)*3, -1)
    original = frame.copy()
    lo, hi = rim_ordinate(frame, view())
    actual = 1000*(100+hypot(38*sin(radians(angle)), 17*cos(radians(angle))))
    assert lo <= actual <= hi and hi-lo <= 4001
    assert np.array_equal(frame, original)


@pytest.mark.parametrize("depth", [350, 600, 900])
def test_recalibrated_depth_contains_programmed_height(depth):
    # Independent pinhole camera, downward ordinate y(z) in pixels, z in mm.
    def y(z):
        return 160-600*z/(depth+z/2)
    marker = round(1000*y(80))
    vertical = Vertical((160000,)*2, (marker-1, marker+1), (-1040000,)*2, (80000,)*2)
    for z in (0, 10, 25, 40):
        frame = np.zeros((200, 240, 3), np.uint8)
        cv2.ellipse(frame, (120, round(y(z))-10), (19, 10), 0, 0, 360, (240,)*3, -1)
        bounds = rim_ordinate(frame, replace(view(), vertical=vertical))
        lo, hi = gap_bounds(vertical, bounds, 0)
        assert lo <= 1000*z <= hi


def test_reject_ambiguous_clipped_and_invalid_profiles():
    frame = np.zeros((200, 240, 3), np.uint8)
    assert rim_ordinate(frame, view()) is None
    for x in (70, 160):
        cv2.ellipse(frame, (x, 100), (25, 15), 0, 0, 360, (240,)*3, -1)
    assert rim_ordinate(frame, view()) is None
    assert rim_ordinate(frame, replace(view(), roi=(20, 30, 115, 111))) is None
    for kw in (dict(pts=True), dict(roi=(0, 0, 257, 12)), dict(segment=0),
               dict(error_mpx=0), dict(supported=1), dict(hidden_um=-1)):
        with pytest.raises(ValueError):
            replace(view(), **kw)


def test_native_grid_and_segment_binding(tmp_path):
    from test_visual_mobile import mobile
    from tools.visual_crossing_execute import mobile_profile

    path = tmp_path / "view.mp4"
    archive = mobile_profile(path, **mobile(path))
    views = tuple(replace(view(), pts=t) for t in archive.native_pts)
    plan = RimPlan(archive, "a"*64, views,
                   SessionClock("generated", archive.clip, "video_position", "reported", 1),
                   Profile(1000, 10000, 3000, 150000000, 40000000, 2, 600000000),
                   "chosen", lambda: True, lambda: True, lambda result: pytest.fail("No publication"))
    for bad in (replace(plan, attempt="b"*64), replace(plan, views=views[1:]),
                replace(plan, views=views[::-1]), replace(plan, archive=replace(archive))):
        with pytest.raises(ValueError):
            bind_rim(bad, archive, plan.attempt, lambda: True)
    scaled = replace(archive, projection=SimpleNamespace(grid_size=(120, 90)))
    with pytest.raises(ValueError):
        bind_rim(replace(plan, archive=scaled), scaled, plan.attempt, lambda: True)
    observe, _ = bind_rim(plan, archive, plan.attempt, lambda: True)
    with pytest.raises(ValueError, match="segment"):
        observe(ObservationRef(archive.clip, 0, 0), None, None, None, SimpleNamespace(segment=2))
