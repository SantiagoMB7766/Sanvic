from fractions import Fraction
from math import ceil, floor
from random import Random

import pytest

from sanvic.offline_projective_pivot import AxisImageSupport, fixed_axis_pivot_gap


def test_separated_and_witnesses():
    rows = [AxisImageSupport(0, (0, 3), (2, 4), 1),
            AxisImageSupport(7, (9, 12), (10, 13), 1)]
    result = fixed_axis_pivot_gap(iter(rows))
    assert result.gap_px == 3
    assert (result.lower_index, result.upper_index) == (7, 0)


def test_tangency_overlap_ties_and_sparse_indices():
    rows = [AxisImageSupport(0, (0, 1), (2, 3)),
            AxisImageSupport(8, (3, 5), (4, 6)),
            AxisImageSupport(12, (3, 7), (4, 6))]
    result = fixed_axis_pivot_gap(rows)
    assert result.gap_px == 0
    assert result.max_lower_px == result.min_upper_px == 3
    assert (result.lower_index, result.upper_index) == (8, 0)
    assert fixed_axis_pivot_gap([rows[0], AxisImageSupport(1, (0, 1), (2, 4))]).gap_px == 0


def test_missing_precedence_and_insufficient_frames():
    a = AxisImageSupport(0, (0, 1), (2, 3))
    b = AxisImageSupport(1, (8, 9), (10, 11))
    assert fixed_axis_pivot_gap([]) is None
    assert fixed_axis_pivot_gap([a]) is None
    assert fixed_axis_pivot_gap([a, b, AxisImageSupport(2, None, (1, 2))]) is None
    assert fixed_axis_pivot_gap([a, AxisImageSupport(2, (1, 2), None)]) is None


@pytest.mark.parametrize('bad', [
    AxisImageSupport(-1, (0, 1), (0, 1)),
    AxisImageSupport(True, (0, 1), (0, 1)),
    AxisImageSupport(1, (2, 1), (0, 1)),
    AxisImageSupport(1, (0, float('nan')), (0, 1)),
    AxisImageSupport(1, (0, 1), (0, float('inf'))),
    AxisImageSupport(1, (0, 1), (0, 1), -0.5),
    AxisImageSupport(1, (0, 1), (0, 1), True),
    AxisImageSupport(1, None, (2, 1)),
])
def test_invalid_inputs(bad):
    with pytest.raises(ValueError):
        fixed_axis_pivot_gap([bad])


def test_duplicate_and_reverse_indices():
    a = AxisImageSupport(1, (0, 1), (0, 1))
    with pytest.raises(ValueError):
        fixed_axis_pivot_gap([a, a])
    with pytest.raises(ValueError):
        fixed_axis_pivot_gap([a, AxisImageSupport(0, (0, 1), (0, 1))])


def test_random_exhaustive_pair_oracle():
    rng = Random(180)
    for _ in range(600):
        rows = []
        intervals = []
        for i in range(rng.randrange(2, 30)):
            a = tuple(sorted(rng.uniform(-100, 100) for _ in range(2)))
            b = tuple(sorted(rng.uniform(-100, 100) for _ in range(2)))
            e = rng.uniform(0, 10)
            rows.append(AxisImageSupport(i, a, b, e))
            intervals.append((Fraction(min(*a, *b))-Fraction(e),
                              Fraction(max(*a, *b))+Fraction(e)))
        oracle = max(Fraction(0), max(lo-hi for lo, _ in intervals for _, hi in intervals))
        result = fixed_axis_pivot_gap(rows)
        assert result.gap_px == oracle
        expanded = [AxisImageSupport(x.index, x.base_px, x.cap_px, x.extra_px + 1) for x in rows]
        assert fixed_axis_pivot_gap(expanded).gap_px <= oracle


def test_positive_depth_perspective_fixed_pivot():
    rng = Random(181)
    for _ in range(100):
        pivot = (rng.uniform(-1, 1), rng.uniform(2, 3))
        rows = []
        for i in range(20):
            nx, nz = rng.uniform(-1, 1), rng.uniform(-1, 1)
            q = rng.uniform(0, 0.255)
            a = (pivot[0]-q*nx, pivot[1]-q*nz)
            b = (pivot[0]+(0.255-q)*nx, pivot[1]+(0.255-q)*nz)
            u, v = 300+500*a[0]/a[1], 300+500*b[0]/b[1]
            rows.append(AxisImageSupport(i, (floor(u), ceil(u)), (floor(v), ceil(v))))
            for k in range(11):
                t = k/10
                x = 300+500*((1-t)*a[0]+t*b[0])/((1-t)*a[1]+t*b[1])
                assert min(u, v)-1e-10 <= x <= max(u, v)+1e-10
        assert fixed_axis_pivot_gap(rows).gap_px == 0
