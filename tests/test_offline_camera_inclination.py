from math import cos, radians, sin

import numpy as np
import pytest

from sanvic.offline_camera_inclination import InclinationModel, inclination_model


def camera_homography(height, body_deg, azimuth, roll, focal, principal):
    beta = radians(body_deg)
    a, r = azimuth, roll
    z = np.array([sin(beta)*cos(a), sin(beta)*sin(a), cos(beta)])
    x = np.array([-sin(a), cos(a), 0.])
    y = np.cross(z, x)
    R = np.vstack((cos(r)*x+sin(r)*y, -sin(r)*x+cos(r)*y, z))
    C = np.array([50., -70., -height])
    K = np.array([[focal, 0, principal[0]], [0, focal, principal[1]], [0, 0, 1.]])
    return np.linalg.inv(K @ np.column_stack((R[:, :2], -R @ C)))


def test_independent_generated_camera_and_scale_invariance():
    rng = np.random.default_rng(42)
    for _ in range(500):
        h = rng.uniform(600, 2400)
        beta = rng.uniform(3, 75)
        H = camera_homography(h, beta, rng.uniform(-3, 3), rng.uniform(-.7, .7),
                              rng.uniform(800, 5000), rng.uniform(100, 1500, 2))
        for scale in (1., -1e-9, 1e9):
            model = inclination_model(H*scale)
            assert model.body_degrees(h) == pytest.approx(beta, abs=1e-9)


def test_height_sensitivity_is_monotone_and_includes_nominal():
    H = camera_homography(1000, 17, .4, .1, 2000, (1000, 500))
    model = inclination_model(H)
    lo, hi = model.height_sensitivity(970, 1030)
    assert lo < model.body_degrees(1000) < hi
    assert model.height_sensitivity(1000, 1000) == (model.body_degrees(1000),)*2


@pytest.mark.parametrize('H', [np.eye(3), np.zeros((3, 3)), np.ones((3, 3)),
                              np.full((3, 3), np.nan), np.zeros((2, 2))])
def test_invalid_homography(H):
    with pytest.raises(ValueError):
        inclination_model(H)


def test_mirrored_floor_rejected():
    H = camera_homography(1000, 17, .4, .1, 2000, (1000, 500))
    with pytest.raises(ValueError):
        inclination_model(np.diag([-1., 1., 1.]) @ H)


@pytest.mark.parametrize('height', [0., -1., 3500., 4000., float('nan'), float('inf')])
def test_invalid_height(height):
    with pytest.raises(ValueError):
        InclinationModel(3500.).body_degrees(height)


def test_invalid_scale_and_reversed_range():
    with pytest.raises(ValueError):
        InclinationModel(0.)
    with pytest.raises(ValueError):
        InclinationModel(3500.).height_sensitivity(1030, 970)
