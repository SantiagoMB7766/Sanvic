from math import pi

import numpy as np
import pytest

from sanvic.offline_camera_inclination import top_transfer_model
from sanvic.offline_visual_roi import VisualRoiProjection
from test_offline_camera_inclination import camera_homography


CENTER = (79.5, 74.5)
CORNERS = ((55., 55.), (104., 55.), (104., 94.), (55., 94.))


def camera():
    H = camera_homography(1000, 17, -pi/2, 0., 1000, (120, 90))
    return H if H[2, 2] > 0 else -H


def projection(*, point_height=0, **overrides):
    params = dict(native_size=(240, 180), grid_size=(240, 180), point_height_mm=point_height,
                  camera_height_mm=(970., 1030.), body_degrees=(16., 18.))
    return VisualRoiProjection((camera(),), **(params | overrides))


def test_exact_grid_transform_and_height_scenario():
    H = camera()
    model = top_transfer_model(H)
    lo = max(970., model.inclination.height_for_body_degrees(16.))
    hi = min(1030., model.inclination.height_for_body_degrees(18.))
    p = (np.array((CENTER, *CORNERS)) + .5) * 2 - .5
    q = np.column_stack((p, np.ones(5))) @ H.T
    q = q[:, :2] / q[:, 2, None]
    result = projection(point_height=255., native_size=(480, 360)).interval(CENTER, CORNERS)
    dense = [model.position(tuple(x), z, h)[0] for x in q
             for z in (0., 255.) for h in np.linspace(lo, hi, 101)]
    assert result[0] <= min(dense) + 1e-10 and result[1] >= max(dense) - 1e-10
    assert result[0] == pytest.approx(min(dense), abs=1e-3)
    assert result[1] == pytest.approx(max(dense), abs=1e-3)


def test_missing_domain_and_invalid_vertices():
    p = projection()
    assert p.interval((-1., 0.), CORNERS) is None
    with pytest.raises(ValueError):
        p.interval((float('nan'), 0.), CORNERS)
    with pytest.raises(ValueError):
        p.interval(CENTER, CORNERS[:3])


def test_projection_owns_homography():
    H = camera()
    p = VisualRoiProjection((H,), native_size=(240, 180), grid_size=(240, 180),
                            point_height_mm=0, camera_height_mm=(970., 1030.),
                            body_degrees=(16., 18.))
    before = p.interval(CENTER, CORNERS)
    H[:] = 0
    assert p.interval(CENTER, CORNERS) == before


@pytest.mark.parametrize('kwargs', [{'camera_height_mm': (100., 200.)},
                                    {'grid_size': (4096, 4096)},
                                    {'body_degrees': (18., 16.)},
                                    {'point_height_mm': True}])
def test_bad_profile(kwargs):
    with pytest.raises(ValueError):
        projection(**kwargs)
