import cv2
import numpy as np
import pytest

from sanvic.offline_geometric import OfflineGeometricAssociation
from sanvic.temporal import ObservationRef

PATCH = np.random.default_rng(42).integers(45, 205, (20, 20), dtype=np.uint8)
BOX = (50, 50, 70, 70)


def frame(*centers, angle=0, scale=1., gain=1., offset=0.):
    gray = np.full((120, 120), 20, dtype=np.uint8)
    for x, y in centers:
        matrix = cv2.getRotationMatrix2D((10, 10), angle, scale)
        matrix[:, 2] += (x-10, y-10)
        p = np.rint(PATCH.astype(float)*gain+offset).astype(np.uint8)
        mask = cv2.warpAffine(np.ones_like(PATCH)*255, matrix, (120, 120))
        warped = cv2.warpAffine(p, matrix, (120, 120))
        gray[mask == 255] = warped[mask == 255]
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def start(**changes):
    params = dict(radius=16, distinct_radius=3, max_error=.12, min_separation=.03,
                  min_texture=.025, max_gap_ns=100)
    params.update(changes)
    return OfflineGeometricAssociation(ObservationRef("lab", 0, 0), frame((60, 60)), BOX, **params)


@pytest.mark.parametrize("angle,scale", [(0, 1.), (-15, .85), (15, 1.15), (-15, 1.), (0, 1.15)])
def test_pose_translation_and_photometry(angle, scale):
    model = start()
    image = frame((63, 58), angle=angle, scale=scale, gain=.8, offset=15)
    before = image.copy()
    ref = ObservationRef("lab", 10, 1)
    result = model.update(ref, image, scene_valid=True)
    assert result.ref == ref and result.center == (63, 58)
    assert result.error < .01 and result.separation >= .03
    np.testing.assert_array_equal(image, before)


@pytest.mark.parametrize("centers,reason", [((), "appearance_mismatch"),
    (((44, 60),), "search_edge"), (((49, 60), (71, 60)), "ambiguous_match")])
def test_terminal_rejection(centers, reason):
    model = start()
    result = model.update(ObservationRef("lab", 10, 1), frame(*centers), scene_valid=True)
    assert result.center is None and result.reason == reason
    with pytest.raises(RuntimeError):
        model.update(ObservationRef("lab", 20, 2), frame((60, 60)), scene_valid=True)


@pytest.mark.parametrize("time,index,valid,reason", [(0, 1, True, "missing_or_unordered_observation"),
    (10, 2, True, "missing_or_unordered_observation"), (101, 1, True, "missing_or_unordered_observation"),
    (10, 1, False, "unknown_scene")])
def test_no_bridge(time, index, valid, reason):
    model = start()
    result = model.update(ObservationRef("lab", time, index), frame((60, 60)), scene_valid=valid)
    assert result.center is None and result.reason == reason and not model._bank


def test_geometry_and_order_rejected():
    model = start()
    assert model.update(ObservationRef("lab", 10, 1), frame((60, 60))[:100], scene_valid=True).reason == "geometry_changed"
    model = start()
    with pytest.raises(ValueError):
        model.update(ObservationRef("other", 10, 1), frame((60, 60)), scene_valid=True)
    assert not model._bank


@pytest.mark.parametrize("changes", [{"radius": 33}, {"radius": True}, {"distinct_radius": 16},
    {"min_texture": float("nan")}, {"min_texture": .001}, {"max_error": 0}, {"max_gap_ns": 0}])
def test_parameter_bounds(changes):
    with pytest.raises(ValueError):
        start(**changes)


def test_bank_bounded_and_close():
    model = start()
    assert 1 <= len(model._bank) <= 9
    assert all(v.mask.shape == v.centered.shape == (model._side, model._side) for v in model._bank)
    model.close()
    model.close()
    assert not model._bank
