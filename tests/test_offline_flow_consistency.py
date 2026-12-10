import cv2
import numpy as np
import pytest

from sanvic.offline_flow_consistency import flow_step


def image():
    a = np.full((160, 160), 100, np.uint8)
    a[55:105, 55:105] = np.random.default_rng(42).integers(0, 256, (50, 50), dtype=np.uint8)
    return a


def step(a, b, point=(80, 80), **kwargs):
    return flow_step(a, b, point, **(dict(max_displacement_px=12, max_cycle_error_px=1.5,
                                        min_eigenvalue=.0001, crop_radius=48) | kwargs))


@pytest.mark.parametrize('dx,dy', [(0, 0), (5, -3), (-5, 3)])
@pytest.mark.parametrize('radius', [None, 48])
def test_translation(dx, dy, radius):
    a = image()
    b = cv2.warpAffine(a, np.float32([[1, 0, dx], [0, 1, dy]]), (160, 160), borderValue=100)
    result = step(a, b, crop_radius=radius)
    assert result.reason == 'cycle_candidate'
    assert result.center == pytest.approx((80+dx, 80+dy), abs=.15)
    assert result.cycle_error_px < .15


def test_rotation_about_anchor():
    a = image()
    b = cv2.warpAffine(a, cv2.getRotationMatrix2D((80, 80), 10, 1), (160, 160), borderValue=100)
    assert step(a, b).center == pytest.approx((80, 80), abs=1)


def test_flat_and_border():
    a = np.full((160, 160), 100, np.uint8)
    assert step(a, a).center is None
    assert step(a, a, point=(1, 1)).reason == 'initial_border'


def test_forward_only_explicit():
    a = image()
    result = step(a, a, check_backward=False)
    assert result.reason == 'forward_only'
    assert result.cycle_error_px is None


def test_cycle_failure_keeps_forward_hypothesis(monkeypatch):
    returns = iter([(np.array([[[53., 48.]]]), np.ones((1, 1)), np.ones((1, 1))),
                    (np.array([[[52., 48.]]]), np.ones((1, 1)), np.ones((1, 1)))])
    monkeypatch.setattr(cv2, 'calcOpticalFlowPyrLK', lambda *args, **kwargs: next(returns))
    result = step(image(), image())
    assert result.reason == 'cycle_mismatch'
    assert result.center is None
    assert result.forward_center == (85, 80)
    assert result.cycle_error_px == 4


@pytest.mark.parametrize('kw', [{'crop_radius': 3}, {'max_cycle_error_px': float('nan')},
                                {'max_displacement_px': True}, {'min_eigenvalue': 0}, {'check_backward': 1}])
def test_invalid(kw):
    with pytest.raises(ValueError):
        step(image(), image(), **kw)


def test_total_occlusion_abstains():
    a = image()
    assert step(a, np.full_like(a, 100)).center is None


def test_identical_appearance_cannot_establish_identity():
    a = image()
    # The bytes could describe an indistinguishable replacement. A cycle
    # candidate cannot distinguish that counterfactual from an unchanged object.
    result = step(a, a.copy())
    assert result.reason == 'cycle_candidate'
    assert result.cycle_error_px == pytest.approx(0, abs=.01)
