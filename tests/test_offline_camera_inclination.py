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


def test_inverse_manual_angle():
    model = InclinationModel(3500.)
    for h in (500., 970., 1000., 1030., 3499.):
        assert model.height_for_body_degrees(model.body_degrees(h)) == pytest.approx(h)
    for angle in (0., -1., 90., float('nan'), float('inf')):
        with pytest.raises(ValueError):
            model.height_for_body_degrees(angle)


def test_top_transfer_independent_camera_projection():
    from sanvic.offline_camera_inclination import top_transfer_model

    rng = np.random.default_rng(20261217)
    for _ in range(500):
        h = rng.uniform(800, 1600)
        beta, az, roll = radians(rng.uniform(8, 50)), rng.uniform(-3, 3), rng.uniform(-.7, .7)
        axis = np.array([sin(beta)*cos(az), sin(beta)*sin(az), cos(beta)])
        x = np.array([-sin(az), cos(az), 0.]); y = np.cross(axis, x)
        R = np.vstack((cos(roll)*x+sin(roll)*y, -sin(roll)*x+cos(roll)*y, axis))
        C = np.r_[rng.uniform(-100, 100, 2), -h]
        f = rng.uniform(800, 3500)
        K = np.array([[f, 0, 1000], [0, f, 600], [0, 0, 1.]])
        P = K @ np.column_stack((R, -R @ C))
        H = np.linalg.inv(P[:, [0, 1, 3]])
        z = 255.; xy = C[:2]+rng.uniform(-100, 100, 2)
        ray = P @ np.r_[xy, -z, 1.]
        q = H @ ray; q = tuple(q[:2]/q[2])
        model = top_transfer_model(H)
        assert model.position(q, z, h) == pytest.approx(xy, abs=1e-8)
        low, high = h*.9, h*1.1
        mn, mx = model.height_envelope(q, z, low, high)
        # Dense sampling exercises every generated interval; the oracle for
        # the nominal ray above is direct independent 3D projection.
        for hh in np.linspace(low, high, 17):
            result = model.position(q, z, hh)
            assert all(a-1e-8 <= v <= b+1e-8 for a, v, b in zip(mn, result, mx, strict=True))
        scaled = top_transfer_model(-H*1e9)
        assert scaled.position(q, z, h) == pytest.approx(xy, abs=1e-8)


def test_interior_stationary_point_and_degenerate_interval():
    from sanvic.offline_camera_inclination import TopTransferModel

    model = TopTransferModel(InclinationModel(2000.), (100., -100.), (-80., 80.))
    q = (0., 0.)
    mn, mx = model.height_envelope(q, 255., 1000., 1400.)
    inner = model.position(q, 255., 1200.)
    assert (mn[0], mx[1]) == pytest.approx(inner)
    assert mn[0] < min(model.position(q, 255., h)[0] for h in (1000., 1400.))
    assert model.height_envelope(q, 255., 1200., 1200.) == (inner, inner)
    assert model.height_envelope(q, 0., 1000., 1400.) == (q, q)


@pytest.mark.parametrize('q,z,lo,hi', [((0., 0.), 255., 1030., 970.),
    ((0., 0.), 255., 255., 1000.), ((0., 0.), 0., 970., 3500.),
    ((float('nan'), 0.), 255., 970., 1030.), ((0.,), 255., 970., 1030.),
    ((0., 0.), -1., 970., 1030.), ((0., 0.), 255., float('nan'), 1030.)])
def test_invalid_transfer(q, z, lo, hi):
    from sanvic.offline_camera_inclination import TopTransferModel

    model = TopTransferModel(InclinationModel(3500.), (1., 2.), (3., 4.))
    with pytest.raises(ValueError):
        model.height_envelope(q, z, lo, hi)
