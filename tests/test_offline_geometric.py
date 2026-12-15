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


@pytest.mark.parametrize("angle,scale", [(a, s) for a in (0, -15, 15, 7) for s in (1., .85, 1.15, .93)])
def test_integral_bank_decision_parity(angle, scale):
    reference, candidate = start(), start(use_integral_moments=True)
    assert all(s is not None for s in candidate._supports)
    for index, center in enumerate(((62, 59), (64, 60), (66, 61), (68, 60)), 1):
        image = frame(center, angle=angle, scale=scale, gain=.8, offset=15)
        ref = ObservationRef("lab", index*10, index)
        expected = reference.update(ref, image, scene_valid=True)
        actual = candidate.update(ref, image, scene_valid=True)
        assert (actual.center, actual.reason) == (expected.center, expected.reason)
        if actual.center is None:
            assert not candidate._bank and not candidate._supports
            break
        assert actual.error == pytest.approx(expected.error, abs=1e-5)
        assert actual.separation == pytest.approx(expected.separation, abs=1e-5)


@pytest.mark.parametrize("centers,reason", [((), "appearance_mismatch"),
    (((44, 60),), "search_edge"), (((49, 60), (71, 60)), "ambiguous_match")])
def test_integral_rejection(centers, reason):
    model = start(use_integral_moments=True)
    assert model.update(ObservationRef("lab", 10, 1), frame(*centers), scene_valid=True).reason == reason
    assert not model._bank and not model._supports


@pytest.mark.parametrize("index,valid,reason", [(2, True, "missing_or_unordered_observation"),
    (1, False, "unknown_scene")])
def test_integral_guard(index, valid, reason):
    model = start(use_integral_moments=True)
    assert model.update(ObservationRef("lab", 10, index), frame((60, 60)), scene_valid=valid).reason == reason
    assert not model._bank and not model._supports


def test_integral_opt_in_and_fallback(monkeypatch):
    import sanvic.offline_geometric as geometric

    assert all(s is None for s in start()._supports)
    with pytest.raises(ValueError):
        start(use_integral_moments=1)

    def unsupported(mask):
        raise ValueError("unsupported")

    monkeypatch.setattr(geometric, "RectangularMask", unsupported)
    model = start(use_integral_moments=True)
    assert all(s is None for s in model._supports)
    ref, image = ObservationRef("lab", 10, 1), frame((63, 58))
    assert model.update(ref, image, scene_valid=True) == start().update(ref, image, scene_valid=True)
    model.close()
    assert not model._supports


@pytest.mark.parametrize("integral", [False, True])
@pytest.mark.parametrize("angle,scale", [(0, 1.), (-15, .85), (15, 1.15), (7, .93)])
def test_padding_pose_parity(integral, angle, scale):
    reference = start(use_integral_moments=integral)
    candidate = start(use_integral_moments=integral, use_padded_correlation=True)
    for index, center in enumerate(((62, 59), (64, 60), (66, 61), (68, 60)), 1):
        image = frame(center, angle=angle, scale=scale, gain=.8, offset=15)
        ref = ObservationRef("lab", index*10, index)
        expected = reference.update(ref, image, scene_valid=True)
        actual = candidate.update(ref, image, scene_valid=True)
        assert (actual.center, actual.reason) == (expected.center, expected.reason)
        if actual.center is None:
            assert not candidate._bank and not candidate._supports
            break
        assert actual.error == pytest.approx(expected.error, abs=1e-5)
        assert actual.separation == pytest.approx(expected.separation, abs=1e-5)


@pytest.mark.parametrize("integral", [False, True])
@pytest.mark.parametrize("centers,reason", [((), "appearance_mismatch"),
    (((44, 60),), "search_edge"), (((49, 60), (71, 60)), "ambiguous_match")])
def test_padding_rejection(integral, centers, reason):
    model = start(use_integral_moments=integral, use_padded_correlation=True)
    ref = ObservationRef("lab", 10, 1)
    assert model.update(ref, frame(*centers), scene_valid=True).reason == reason
    with pytest.raises(RuntimeError):
        model.update(ObservationRef("lab", 20, 2), frame((60, 60)), scene_valid=True)


@pytest.mark.parametrize("index,valid,reason", [(2, True, "missing_or_unordered_observation"),
    (1, False, "unknown_scene")])
def test_padding_guard(index, valid, reason):
    model = start(use_integral_moments=True, use_padded_correlation=True)
    assert model.update(ObservationRef("lab", 10, index), frame((60, 60)), scene_valid=valid).reason == reason
    assert not model._bank and not model._supports


def test_padding_explicit_and_default(monkeypatch):
    import sanvic.offline_geometric as geometric

    with pytest.raises(ValueError):
        start(use_padded_correlation=1)

    def forbidden(*args):
        pytest.fail("Padding must be explicit")

    monkeypatch.setattr(geometric, "padded_ccorr", forbidden)
    assert start().update(ObservationRef("lab", 10, 1), frame((63, 58)), scene_valid=True).center == (63, 58)


@pytest.mark.parametrize("integral", [False, True])
@pytest.mark.parametrize("padding", [False, True])
def test_maximum_search_with_readonly_noncontiguous_frame(integral, padding):
    patch = np.random.default_rng(42).integers(45, 205, (64, 64), dtype=np.uint8)
    gray = np.full((200, 400), 20, dtype=np.uint8)[:, ::2]
    gray[68:132, 68:132] = patch
    initial = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    model = OfflineGeometricAssociation(
        ObservationRef("lab", 0, 0), initial, (68, 68, 132, 132),
        radius=32, distinct_radius=3, max_error=.12, min_separation=.03,
        min_texture=.025, max_gap_ns=100, use_integral_moments=integral,
        use_padded_correlation=padding,
    )
    bank = [(v.mask.copy(), v.centered.copy()) for v in model._bank]
    backing = np.full((200, 400, 3), 20, dtype=np.uint8)
    image = backing[:, ::2]
    image[69:133, 71:135] = patch[:, :, None]
    before = backing.copy()
    image.setflags(write=False)
    result = model.update(ObservationRef("lab", 10, 1), image, scene_valid=True)
    assert result.center == (103, 101) and result.reason == "visual_candidate"
    assert result.error < .01
    np.testing.assert_array_equal(backing, before)
    for variant, (mask, centered) in zip(model._bank, bank, strict=True):
        np.testing.assert_array_equal(variant.mask, mask)
        np.testing.assert_array_equal(variant.centered, centered)
