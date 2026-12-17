from dataclasses import asdict

import cv2
import numpy as np
import pytest

from sanvic.offline_basal_arc import locate_basal_arc


def test_dark_lower_arc_against_light_floor():
    gray = np.full((120, 160), 180, np.uint8)
    cv2.ellipse(gray, (80, 65), (27, 10), 0, 0, 360, 40, -1)
    result = locate_basal_arc(gray, (80., 45.), 40.)
    assert result.arc is not None
    assert abs(result.arc.center[0]-80) <= 3
    assert abs(result.arc.center[1]-65) <= 4
    assert result.arc.sectors >= 8


def test_inverse_contrast_and_flat_image_abstain():
    gray = np.full((120, 160), 40, np.uint8)
    assert locate_basal_arc(gray, (80., 45.), 40.).arc is None
    cv2.ellipse(gray, (80, 65), (27, 10), 0, 0, 360, 180, -1)
    assert locate_basal_arc(gray, (80., 45.), 40.).arc is None


def test_crop_equivariance_with_halo():
    gray = np.full((180, 240), 180, np.uint8)
    cv2.ellipse(gray, (120, 95), (27, 10), 0, 0, 360, 40, -1)
    a = locate_basal_arc(gray, (120., 75.), 40.)
    b = locate_basal_arc(gray[20:160, 30:210], (90., 55.), 40.)
    assert a.arc is not None and b.arc is not None
    assert a.arc.center == (b.arc.center[0]+30, b.arc.center[1]+20)
    assert (a.arc.axes, a.arc.sectors, a.score, a.separation) == (
        b.arc.axes, b.arc.sectors, b.score, b.separation,
    )


def test_outside_and_clipped_do_not_use_padding_as_evidence():
    gray = np.full((100, 100), 0, np.uint8)
    assert locate_basal_arc(gray, (-1., 40.), 40.).reason == 'label_outside_image'
    for point in ((0., 0.), (99., 20.), (50., 99.)):
        assert locate_basal_arc(gray, point, 40.).arc is None


@pytest.mark.parametrize('point,width', [((50., 40.), 0.), ((50., 40.), 129.),
    ((50., 40.), True), ((float('nan'), 40.), 40.), ([50., 40.], 40.)])
def test_reject_bad_label(point, width):
    with pytest.raises(ValueError):
        locate_basal_arc(np.zeros((100, 100), np.uint8), point, width)


@pytest.mark.parametrize('gray', [np.zeros((20, 20, 3), np.uint8),
    np.zeros((20, 20), np.float32), np.zeros((1, 20), np.uint8)])
def test_reject_bad_image(gray):
    with pytest.raises(ValueError):
        locate_basal_arc(gray, (10., 10.), 40.)


def test_noncontiguous_input_is_deterministic():
    gray = np.full((120, 160), 180, np.uint8)
    cv2.ellipse(gray, (80, 65), (27, 10), 0, 0, 360, 40, -1)
    view = gray[:, ::-1]
    assert asdict(locate_basal_arc(view, (79., 45.), 40.)) == asdict(
        locate_basal_arc(view.copy(), (79., 45.), 40.),
    )


def test_two_distant_competing_arcs_abstain():
    gray = np.full((120, 160), 180, np.uint8)
    for x in (66, 94):
        cv2.ellipse(gray, (x, 65), (13, 6), 0, 0, 360, 40, -1)
    result = locate_basal_arc(gray, (80., 54.2), 24.)
    assert result.arc is None and result.reason == 'ambiguous_arc'
    assert result.separation == 0
