import cv2
import numpy as np
import pytest

from sanvic.offline_padded_correlation import padded_ccorr


@pytest.mark.parametrize("shape,output", [((1, 1), (1, 1)), ((9, 13), (17, 33)),
    ((35, 35), (17, 17)), ((63, 63), (33, 33)), ((63, 63), (49, 49)),
    ((111, 111), (65, 65)), ((111, 17), (1, 65))])
def test_original_domain(shape, output):
    rng = np.random.default_rng(42)
    th, tw = shape
    oh, ow = output
    region = rng.uniform(-1, 1, (th+oh-1, tw+ow-1)).astype(np.float32)
    template = rng.uniform(-1, 1, shape).astype(np.float32)
    before = region.copy(), template.copy()
    expected = cv2.matchTemplate(region, template, cv2.TM_CCORR)
    actual = padded_ccorr(region, template)
    assert actual.shape == output and actual.dtype == np.float32
    assert actual.flags.c_contiguous
    np.testing.assert_allclose(actual, expected, rtol=2e-5, atol=2e-4)
    for y, x in ((0, 0), (oh-1, ow-1)):
        direct = np.sum(region[y:y+th, x:x+tw].astype(np.float64)*template)
        assert actual[y, x] == pytest.approx(direct, abs=2e-4)
    np.testing.assert_array_equal(region, before[0])
    np.testing.assert_array_equal(template, before[1])


def test_mask_and_constant():
    region = np.ones((78, 78), dtype=np.float32)
    mask = np.zeros((62, 62), dtype=np.float32)
    mask[10:30, 20:40] = 1
    np.testing.assert_allclose(padded_ccorr(region, mask), 400, atol=2e-4)


@pytest.mark.parametrize("region,template", [
    (np.zeros((2, 2), dtype=np.float64), np.zeros((1, 1), dtype=np.float32)),
    (np.zeros((176, 1), dtype=np.float32), np.zeros((1, 1), dtype=np.float32)),
    (np.zeros((66, 1), dtype=np.float32), np.zeros((1, 1), dtype=np.float32)),
    (np.zeros((2, 2), dtype=np.float32), np.zeros((3, 3), dtype=np.float32)),
    (np.full((2, 2), np.nan, dtype=np.float32), np.zeros((1, 1), dtype=np.float32)),
    (np.zeros((2, 2), dtype=np.float32), np.full((1, 1), 2, dtype=np.float32)),
    (np.zeros((0, 2), dtype=np.float32), np.zeros((1, 1), dtype=np.float32)),
    (np.zeros((112, 112), dtype=np.float32), np.zeros((112, 112), dtype=np.float32)),
])
def test_invalid(region, template):
    with pytest.raises(ValueError):
        padded_ccorr(region, template)
