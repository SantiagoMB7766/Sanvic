from fractions import Fraction
from itertools import product

import pytest

from sanvic.offline_motion_envelope import MotionSample
from sanvic.offline_temporal_bounds import ZeroSupport, possible_zero_times

S = 10**9


def solve(bands, v=2, gap=S):
    rows = tuple(MotionSample(i, i * S, band) for i, band in enumerate(bands))
    return possible_zero_times(rows, speed_um_s=v, max_gap_ns=gap)


def test_disjoint_tangencies_and_merging():
    assert solve([(1, 1)] * 3).windows_ns == (
        (S // 2, S // 2),
        (3 * S // 2, 3 * S // 2),
    )
    assert solve([(-1, -1), (-2, 2), (1, 1)], 3).windows_ns == (
        (Fraction(S, 3), Fraction(5 * S, 3)),
    )
    assert solve([(0, 0), (1, 1), (0, 0)], 1).windows_ns == ((0, 0), (2 * S, 2 * S))


def test_nonlocal_constraints_and_clock_precision():
    t = 2**63 - 11
    rows = tuple(
        MotionSample(i, t + dt, b)
        for i, (dt, b) in enumerate(
            [(0, (6, 6)), (2, (-9, 9)), (8, (-9, 9)), (10, (-2, -2))]
        )
    )
    assert possible_zero_times(rows, speed_um_s=S, max_gap_ns=6).windows_ns == (
        (t + 6, t + 8),
    )


def test_coverage_and_static():
    assert solve([(0, 1), (-1, 0)], 0).windows_ns == ((0, S),)
    assert solve([(1, 2)] * 2, 0) == ZeroSupport("bounded")
    assert solve([(1, 2), (-2, 0)], 0) == ZeroSupport("inconsistent")
    assert solve([None, (0, 0)]) == ZeroSupport("unobserved")
    assert solve([(0, 0)] * 2, gap=S - 1) == ZeroSupport("unobserved")
    with pytest.raises(ValueError):
        solve([(0, 0)] * 2, True)


def test_against_finite_state_reachability():
    # Half-second grid, speed 2 um/s. Integer endpoints and unit reach
    # make integer state enumeration exact at all five grid instants.
    for bands in product([(-2, -2), (-2, 1), (0, 0), (1, 2), (2, 2)], repeat=3):
        paths = {(x,) for x in range(bands[0][0], bands[0][1] + 1)}
        for i in range(1, 5):
            lo, hi = bands[i // 2] if i % 2 == 0 else (-3, 3)
            paths = {
                p + (x,)
                for p in paths
                for x in range(p[-1] - 1, p[-1] + 2)
                if lo <= x <= hi
            }
        result = solve(bands)
        assert (result.status == "inconsistent") == (not paths)
        for i in range(5):
            assert any(a <= i * S // 2 <= b for a, b in result.windows_ns) == any(
                p[i] == 0 for p in paths
            )


def test_lab():
    from test_temporal_notebook import execute_notebook

    lab = execute_notebook("04_temporal_bounds.ipynb", 2)
    assert lab["lost"].status == "unobserved"
    assert len(lab["support"].windows_ns) == 2
