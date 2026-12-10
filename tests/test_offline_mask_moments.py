import cv2
import numpy as np
import pytest

from sanvic.offline_mask_moments import IntegralMoments, RectangularMask


@pytest.mark.parametrize("angle", [0, -15, 15, 30, 45])
@pytest.mark.parametrize("scale", [.85, 1., 1.15])
def test_rotated_mask_against_direct_sums(angle, scale):
    rng = np.random.default_rng(42)
    patch = np.ones((16, 21), dtype=np.float32)
    transform = cv2.getRotationMatrix2D((10, 8), angle, scale)
    transform[:, 2] += (19, 21)
    mask = cv2.warpAffine(patch, transform, (59, 59)) >= .999
    support = RectangularMask(mask)
    assert support.count == np.count_nonzero(mask)
    region = rng.random((65, 66), dtype=np.float32)
    original = region.copy()
    total, square = IntegralMoments(region).moments(support)
    assert total.shape == square.shape == (7, 8)
    for y, x in np.ndindex(total.shape):
        selected = region[y:y+59, x:x+59][mask].astype(np.float64)
        assert total[y, x] == pytest.approx(selected.sum(), abs=1e-10, rel=0)
        assert square[y, x] == pytest.approx(np.dot(selected, selected), abs=1e-10, rel=0)
    np.testing.assert_array_equal(region, original)


def test_disconnected_rows_and_constant_region():
    mask = np.array([[1, 1, 0], [0, 0, 0], [1, 1, 0]], dtype=bool)
    support = RectangularMask(mask)
    assert support.rectangles == ((0, 1, 0, 2), (2, 3, 0, 2))
    total, square = IntegralMoments(np.full((6, 6), .25, np.float32)).moments(support)
    np.testing.assert_array_equal(total, 1.)
    np.testing.assert_array_equal(square, .25)
    np.testing.assert_array_equal(square-total*total/support.count, 0.)


@pytest.mark.parametrize("mask", [np.zeros((2, 2), bool), np.array([[1, 0, 1]], bool),
    np.ones((112, 1), bool), np.ones((1, 1), np.uint8), np.ones((1,), bool)])
def test_invalid_masks(mask):
    with pytest.raises(ValueError):
        RectangularMask(mask)


@pytest.mark.parametrize("region", [np.ones((176, 1), np.float32), np.zeros((0, 1), np.float32),
    np.ones((1, 1), np.float64), np.full((1, 1), np.nan, np.float32),
    np.full((1, 1), -1, np.float32), np.full((1, 1), 2, np.float32)])
def test_invalid_regions(region):
    with pytest.raises(ValueError):
        IntegralMoments(region)


def test_search_surface_bounds_and_reuse():
    integral = IntegralMoments(np.ones((75, 75), np.float32))
    for mask_size in (11, 75):
        support = RectangularMask(np.ones((mask_size, mask_size), bool))
        total, square = integral.moments(support)
        np.testing.assert_array_equal(total, mask_size**2)
        np.testing.assert_array_equal(square, total)
    with pytest.raises(ValueError):
        integral.moments(RectangularMask(np.ones((10, 10), bool)))
    with pytest.raises(ValueError):
        integral.moments(RectangularMask(np.ones((76, 76), bool)))


def test_maximum_support_and_surface():
    support = RectangularMask(np.ones((111, 111), dtype=bool))
    total, square = IntegralMoments(np.full((175, 175), .5, np.float32)).moments(support)
    assert total.shape == square.shape == (65, 65)
    np.testing.assert_array_equal(total, 111**2*.5)
    np.testing.assert_array_equal(square, 111**2*.25)
