from fractions import Fraction as F
from itertools import product

import pytest

from sanvic.offline_grid_consistency import cross_ratio_interval, oriented_area_interval


def test_projective_equal_spacing_exact():
    # Project four points under a non-affine fractional linear map.
    values = tuple(F(7*x+2, x+5) for x in range(4))
    expected = (F(4, 3), F(4, 3))
    assert cross_ratio_interval(values, 0) == expected
    assert cross_ratio_interval(tuple(-v for v in values), 0) == expected
    assert oriented_area_interval(tuple((v, 3*v+2) for v in values[:3]), 0) == (0, 0)


def test_ratio_exact_against_all_corners_and_interior():
    coords = (F(3), F(11), F(20), F(35))
    e = F(1, 2)
    ratios = []
    for delta in product((-e, F(0), e), repeat=4):
        a, b, c, d = (v+u for v, u in zip(coords, delta, strict=True))
        ratios.append(((a-c)/(a-d))/((b-c)/(b-d)))
    assert cross_ratio_interval(coords, e) == (min(ratios), max(ratios))


def test_area_exact_against_independent_determinant_oracle():
    points = ((F(1), F(2)), (F(7), F(4)), (F(13), F(8)))
    e = F(1, 4)
    values = []
    for delta in product((-e, F(0), e), repeat=6):
        a, b, c, d, f, g = (v+u for v, u in zip(
            points[0]+points[1]+points[2], delta, strict=True))
        values.append(a*d+c*g+f*b-b*c-d*f-g*a)
    assert oriented_area_interval(points, e) == (min(values), max(values))


def test_non_collinear_and_spacing_inconsistent():
    lo, hi = oriented_area_interval(((0, 0), (10, 4), (20, 0)), 1)
    assert hi < 0 and lo <= hi
    lo, hi = cross_ratio_interval((0, 10, 12, 30), F(1, 10))
    assert not lo <= F(4, 3) <= hi
    # A collinear triple alone does not establish uniform spacing.
    assert oriented_area_interval(((0, 0), (10, 0), (12, 0)), 0) == (0, 0)


def test_enclosures_expand_and_order_failure_is_unknown():
    points = ((1, 2), (5, 6), (9, 10))
    small = oriented_area_interval(points, F(1, 4))
    large = oriented_area_interval(points, 1)
    assert large[0] <= small[0] <= 0 <= small[1] <= large[1]
    small = cross_ratio_interval((0, 10, 20, 30), 1)
    large = cross_ratio_interval((0, 10, 20, 30), 2)
    assert large[0] <= small[0] <= F(4, 3) <= small[1] <= large[1]
    assert cross_ratio_interval((0, 10, 20, 30), 5) is None
    assert cross_ratio_interval((0, 2, 1, 3), 0) is None
    assert cross_ratio_interval((0, 0, 0, 0), 0) is None


@pytest.mark.parametrize('bad', [-1, True, float('nan'), float('inf'), '1', 1_000_001])
def test_invalid_radius(bad):
    with pytest.raises(ValueError):
        oriented_area_interval(((0, 0), (1, 0), (2, 0)), bad)
    with pytest.raises(ValueError):
        cross_ratio_interval((0, 1, 2, 3), bad)


def test_invalid_points():
    with pytest.raises(ValueError):
        oriented_area_interval(((0, 0), (1, 1)), 0)
    with pytest.raises(ValueError):
        oriented_area_interval(((0, 0), (1, 1), (2, True)), 0)
    with pytest.raises(ValueError):
        cross_ratio_interval((0, 1, 2), 0)
    with pytest.raises(ValueError):
        cross_ratio_interval((0, 1, 2, float('nan')), 0)
