from dataclasses import replace

import cv2
import numpy as np
import pytest

from sanvic.offline_base_rim import RimEllipse, fit_rim_points, locate_base_rim


def points(angle=.3, span=2*np.pi, n=256):
    t = np.linspace(0, span, n, endpoint=False)
    q = np.column_stack((45*np.cos(t), 24*np.sin(t)))
    return q @ np.array(((np.cos(angle), np.sin(angle)), (-np.sin(angle), np.cos(angle)))) + (110, 80)


@pytest.mark.parametrize('angle', [0., .3, 1., 2.4])
def test_known_ellipse_and_independent_sampled_extrema(angle):
    p = points(angle)
    fit = fit_rim_points(p)
    assert fit is not None and fit.angular_bins == 16
    assert fit.center == pytest.approx((110, 80), abs=1e-4)
    assert sorted(fit.axes) == pytest.approx([24, 45], abs=1e-4)
    bounds = fit.image_envelope(.01)
    assert np.all(p[:, 0] > bounds[0]) and np.all(p[:, 0] < bounds[2])
    assert np.all(p[:, 1] > bounds[1]) and np.all(p[:, 1] < bounds[3])
    assert fit.radial_max_px < 1e-4


@pytest.mark.parametrize('span', [.5*np.pi, np.pi, 1.25*np.pi])
def test_partial_arcs_do_not_invent_complete_rim(span):
    assert fit_rim_points(points(span=span)) is None


def test_collinear_insufficient_and_invalid_points():
    assert fit_rim_points(np.column_stack((np.arange(100), np.arange(100)))) is None
    assert fit_rim_points(points(n=10)) is None
    for bad in [np.zeros((513, 2)), np.full((20, 2), np.nan), np.zeros((20, 3))]:
        with pytest.raises(ValueError):
            fit_rim_points(bad)


def test_large_coordinate_offset_preserves_known_geometry():
    fit = fit_rim_points(points(.3)+700_000)
    assert fit.center == pytest.approx((700_110, 700_080), abs=1e-4)
    assert sorted(fit.axes) == pytest.approx([24, 45], abs=1e-4)
    assert fit.radial_max_px < 1e-4


def filled(angle=0, offset=(0, 0)):
    a = np.zeros((190, 260), np.uint8)
    cv2.ellipse(a, (120+offset[0], 95+offset[1]), (45, 28), angle, 0, 360, 255, -1)
    return a


@pytest.mark.parametrize('angle', [0, 20, 45, 90])
def test_single_canny_band_counts_once(angle):
    r = locate_base_rim(filled(angle), (45, 25, 195, 165))
    assert r.reason == 'image_rim' and len(r.candidates) == 1
    assert r.selected.center == pytest.approx((120, 95), abs=.5)
    assert sorted(r.selected.axes) == pytest.approx([28, 45], abs=1.)


def test_roi_translation_is_applied_exactly_once_and_input_unchanged():
    a = filled(offset=(20, 10))
    before = a.copy()
    r = locate_base_rim(a, (65, 35, 215, 175))
    assert r.selected.center == pytest.approx((140, 105), abs=.5)
    np.testing.assert_array_equal(a, before)


def test_distinct_concentric_rims_are_not_silently_merged():
    a = filled()
    cv2.ellipse(a, (120, 95), (25, 15), 0, 0, 360, 0, -1)
    r = locate_base_rim(a, (45, 25, 195, 165))
    assert r.reason == 'ambiguous_rims' and len(r.candidates) >= 2
    assert r.selected is None


def test_blank_occlusion_and_border_abstain():
    assert locate_base_rim(np.zeros((190, 260), np.uint8), (45, 25, 195, 165)).selected is None
    a = filled()
    a[:100] = 0
    assert locate_base_rim(a, (45, 25, 195, 165)).selected is None
    assert locate_base_rim(filled(), (90, 70, 150, 120)).selected is None


@pytest.mark.parametrize('kwargs', [{'roi': (0, 0, 260, 190)}, {'roi': (0, 0, 1, 1)},
                                   {'canny': (120, 60)}, {'canny': (True, 120)},
                                   {'residual_px': float('nan')}, {'max_axis_px': float('inf')}])
def test_invalid_profile(kwargs):
    args = dict(roi=(45, 25, 195, 165)) | kwargs
    with pytest.raises(ValueError):
        locate_base_rim(filled(), **args)


@pytest.mark.parametrize('change', [{'center': (float('nan'), 0)}, {'axes': (-1, 2)},
                                   {'angular_bins': 3}, {'radial_max_px': float('inf')}])
def test_ellipse_validation(change):
    good = RimEllipse((110., 80.), (45., 24.), .3, 16, 256, 0.)
    with pytest.raises(ValueError):
        replace(good, **change)


def test_bounded_work_on_fragmented_edges():
    a = np.zeros((256, 256), np.uint8)
    for x in range(2, 242, 16):
        for y in range(2, 242, 16):
            a[y:y+8, x:x+8] = 255
    r = locate_base_rim(a, (0, 0, 256, 256))
    assert r.reason == 'component_limit' and not r.candidates
