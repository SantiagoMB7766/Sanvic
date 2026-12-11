"""Exact regression oracle for bounded mask run extraction."""

import numpy as np
import pytest

from sanvic.offline_mask_moments import IntegralMoments, RectangularMask


def _reference(mask):
    rectangles = []
    for y, row in enumerate(mask):
        indices = [x for x, value in enumerate(row) if value]
        if not indices:
            continue
        x0, x1 = indices[0], indices[-1] + 1
        if len(indices) != x1-x0:
            raise ValueError("Mask row has multiple runs")
        if rectangles and rectangles[-1][1:] == (y, x0, x1):
            rectangles[-1] = (rectangles[-1][0], y+1, x0, x1)
        else:
            rectangles.append((y, y+1, x0, x1))
    if not rectangles:
        raise ValueError("Empty mask")
    return tuple(rectangles), sum((y1-y0)*(x1-x0) for y0, y1, x0, x1 in rectangles)


@pytest.mark.parametrize("height", [1, 8, 39, 40, 59, 111])
@pytest.mark.parametrize("width", [1, 17, 111])
def test_runs_equal_reference(height, width):
    rng = np.random.default_rng(height*1000+width)
    for i in range(24):
        mask = np.zeros((height, width), dtype=bool)
        for y in range(height):
            if rng.random() < i/25:
                continue
            x0 = int(rng.integers(width))
            x1 = int(rng.integers(x0+1, width+1))
            mask[y, x0:x1] = True
        for view in (mask, mask[::-1], mask[:, ::-1], mask[::2, ::2]):
            original = view.copy()
            if not view.any():
                with pytest.raises(ValueError, match="Empty mask"):
                    RectangularMask(view)
            else:
                expected = _reference(view)
                actual = RectangularMask(view)
                assert (actual.rectangles, actual.count) == expected
                assert actual.shape == view.shape
            np.testing.assert_array_equal(view, original)


@pytest.mark.parametrize("row", [0, 20, 39, 110])
def test_split_row_rejected(row):
    mask = np.zeros((111, 111), dtype=bool)
    mask[row, (0, 110)] = True
    with pytest.raises(ValueError, match="multiple runs"):
        RectangularMask(mask)


def test_empty_gaps_do_not_merge_and_moments_match_direct():
    mask = np.zeros((59, 59), dtype=bool)
    mask[0:10, 0:12] = True
    mask[11:40, 0:12] = True
    mask[40:, 2:14] = True
    support = RectangularMask(mask)
    assert support.rectangles == ((0, 10, 0, 12), (11, 40, 0, 12), (40, 59, 2, 14))
    region = np.random.default_rng(42).integers(0, 257, (63, 64)).astype(np.float32)/256
    total, square = IntegralMoments(region).moments(support)
    for y, x in np.ndindex(total.shape):
        selected = region[y:y+59, x:x+59][mask].astype(np.float64)
        assert total[y, x] == selected.sum()
        assert square[y, x] == np.dot(selected, selected)
