import numpy as np
import pytest

from sanvic.offline_static_registration import fit_static_registration


POINTS = np.array([[0, 0], [200, 0], [400, 0], [600, 0], [0, 200],
                   [600, 200], [0, 400], [200, 400], [400, 400], [600, 400]], float)


def _brute(a, b):
    x = np.column_stack((a, np.ones(len(a))))
    return np.array([x[k] @ np.linalg.lstsq(np.delete(x, k, axis=0),
                     np.delete(b, k, axis=0), rcond=None)[0] for k in range(len(x))])


def test_exact_affine_and_inverse():
    m = np.array([[1.003, .005, 2.], [-.008, .999, -3.], [0, 0, 1.]])
    b = POINTS @ m[:2, :2].T + m[:2, 2]
    r = fit_static_registration(POINTS, b)
    np.testing.assert_allclose(r.current_from_reference, m, atol=1e-10)
    np.testing.assert_allclose(np.array(r.reference_from_current) @ m, np.eye(3), atol=1e-10)
    np.testing.assert_allclose(r.loo_prediction_px, b, atol=1e-10)
    assert max(r.loo_error_px) < 1e-10


@pytest.mark.parametrize('count', [6, 8, 10, 32])
def test_deleted_residual_equivalence(count):
    rng = np.random.default_rng(20261217+count)
    for _ in range(50):
        a = rng.uniform(-1000, 1000, (count, 2))
        b = a @ np.array([[1.005, -.002], [.003, .998]]) + rng.normal(0, .4, a.shape)
        r = fit_static_registration(a, b)
        p = _brute(a, b)
        np.testing.assert_allclose(r.loo_prediction_px, p, atol=1e-8, rtol=0)
        np.testing.assert_allclose(r.loo_error_px, np.linalg.norm(p-b, axis=1), atol=1e-8, rtol=0)


def test_large_translation_of_coordinate_origin():
    a = POINTS + [900000, -900000]
    b = a + [.25, -.125]
    r = fit_static_registration(a, b)
    np.testing.assert_allclose(r.loo_prediction_px, b, atol=1e-9, rtol=0)


@pytest.mark.parametrize('a,b', [
    (POINTS[:5], POINTS[:5]), (POINTS, POINTS[:-1]),
    (np.zeros((10, 2)), POINTS), (POINTS, np.zeros((10, 2))),
    (np.full_like(POINTS, np.nan), POINTS), (POINTS, np.full_like(POINTS, np.inf)),
    (POINTS+1e7, POINTS), (np.zeros((33, 2)), np.zeros((33, 2))),
    (np.column_stack((np.arange(6.), np.zeros(6))), POINTS[:6]),
    (np.array([[0,0],[1,0],[2,0],[3,0],[4,0],[0,1.]]), POINTS[:6]),
    (POINTS, np.column_stack((np.arange(10.), np.zeros(10)))),
])
def test_reject_bad_geometry(a, b):
    with pytest.raises(ValueError):
        fit_static_registration(a, b)
