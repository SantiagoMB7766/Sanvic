from fractions import Fraction
from itertools import combinations, combinations_with_replacement
from random import Random

import pytest

from sanvic.offline_projective_pivot import (
    AxisImageSupport2D,
    fixed_axis_pivot_separation_2d,
)


def point(x, y):
    return (x, y, x, y)


def test_diagonal_and_margin():
    a = AxisImageSupport2D(0, point(0, 0), point(2, 2))
    b = AxisImageSupport2D(7, point(0, 1), point(2, 3))
    result = fixed_axis_pivot_separation_2d(a, b)
    assert result.normal == (Fraction(-1, 2), Fraction(1, 2))
    assert result.gap_px == Fraction(1, 2)
    assert (result.first_index, result.last_index) == (0, 7)
    assert fixed_axis_pivot_separation_2d(
        AxisImageSupport2D(0, a.base_px, a.cap_px, 0.25),
        AxisImageSupport2D(7, b.base_px, b.cap_px, 0.25),
    ).gap_px == 0


@pytest.mark.parametrize('a,b,gap', [
    ((0, 0, 0, 0), (1, 1, 1, 1), 1),
    ((0, 0, 1, 1), (1, 1, 2, 2), 0),
    ((0, 0, 2, 2), (1, 1, 1, 1), 0),
    ((0, 0, 2, 2), (-2, -2, -1, -1), 1),
])
def test_rectangles_and_points(a, b, gap):
    result = fixed_axis_pivot_separation_2d(
        AxisImageSupport2D(0, a, a), AxisImageSupport2D(1, b, b),
    )
    assert result.gap_px == gap


def test_collinear_segments_and_missing():
    a = AxisImageSupport2D(0, point(0, 0), point(1, 1))
    b = AxisImageSupport2D(2, point(2, 2), point(3, 3))
    assert fixed_axis_pivot_separation_2d(a, b).gap_px == 1
    assert fixed_axis_pivot_separation_2d(a, AxisImageSupport2D(1, None, point(1, 1))) is None


@pytest.mark.parametrize('bad', [
    AxisImageSupport2D(True, point(0, 0), point(1, 1)),
    AxisImageSupport2D(-1, point(0, 0), point(1, 1)),
    AxisImageSupport2D(0, None, (1, 0, 0, 1)),
    AxisImageSupport2D(1, point(0, 0), point(1, 1), -0.5),
    AxisImageSupport2D(1, point(0, 0), point(float('nan'), 1)),
    AxisImageSupport2D(1, point(0, 0), (0, 0, 1)),
])
def test_invalid(bad):
    with pytest.raises(ValueError):
        fixed_axis_pivot_separation_2d(bad, AxisImageSupport2D(4, point(0, 0), point(1, 1)))


def test_order():
    a = AxisImageSupport2D(0, point(0, 0), point(1, 1))
    with pytest.raises(ValueError):
        fixed_axis_pivot_separation_2d(a, a)


def orient(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on_segment(a, b, p):
    return orient(a, b, p) == 0 and all(min(x, y) <= z <= max(x, y) for x, y, z in zip(a, b, p))


def intersects(a, b, c, d):
    if any((on_segment(a, b, c), on_segment(a, b, d), on_segment(c, d, a), on_segment(c, d, b))):
        return True
    return orient(a, b, c)*orient(a, b, d) < 0 and orient(c, d, a)*orient(c, d, b) < 0


def inside(p, points):
    for a, b, c in combinations(points, 3):
        if orient(a, b, c):
            turns = (orient(a, b, p), orient(b, c, p), orient(c, a, p))
            if min(turns) >= 0 or max(turns) <= 0:
                return True
    return False


def oracle(a, b):
    # No hull construction or projection: all input segments and triangles.
    return (any(intersects(*s, *t) for s in combinations_with_replacement(a, 2)
                for t in combinations_with_replacement(b, 2))
            or any(inside(p, b) for p in a) or any(inside(p, a) for p in b))


def test_generated_independent_oracle():
    rng = Random(1802)
    def row(index):
        rects = []
        points = []
        margin = rng.randrange(3)
        for _ in range(2):
            x, y = rng.randrange(-8, 9), rng.randrange(-8, 9)
            w, h = rng.randrange(3), rng.randrange(3)
            rects.append((x, y, x+w, y+h))
            points.extend((u, v) for u in (x-margin, x+w+margin) for v in (y-margin, y+h+margin))
        return AxisImageSupport2D(index, *rects, margin), list(set(points))
    for _ in range(240):
        a, pa = row(0)
        b, pb = row(1)
        result = fixed_axis_pivot_separation_2d(a, b)
        assert (result.gap_px == 0) == oracle(pa, pb)
        nx, ny = result.normal
        assert abs(nx)+abs(ny) == 1
        assert result.first_upper_px == max(nx*x+ny*y for x, y in pa)
        assert result.last_lower_px == min(nx*x+ny*y for x, y in pb)
