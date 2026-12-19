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

    lab = execute_notebook("04_temporal_bounds.ipynb", 6)
    assert lab["rotating"]((3, 5)).forced_direction == 1
    assert lab["rotating"]((4, 5)).forced_direction is None
    assert lab["edge"].forced_direction is None
    assert lab["edge"].windows_ns == ((S//4, 3*S//4),)
    assert lab["sensitivity"].first_feasible_um_s == 4
    assert lab["sensitivity"].first_uncertified_um_s == 6
    assert lab["sensitivity"].direction_at_first == 1
    assert lab["lost"].status == "unobserved"
    assert len(lab["support"].windows_ns) == 2


def planar(xs, ys, vx=2, vy=2, segment=(-1, 1)):
    from sanvic.offline_temporal_bounds import finite_segment_support

    def axis(bands):
        return tuple(MotionSample(i, i * S, band) for i, band in enumerate(bands))

    return finite_segment_support(
        axis(xs),
        axis(ys),
        normal_speed_um_s=vx,
        tangent_speed_um_s=vy,
        segment_um=segment,
        max_gap_ns=S,
    )


def test_same_sign_change_can_miss_touch_or_pass_inside():
    x = [(-1, -1), (1, 1)]
    center = ((S // 2, S // 2),)
    assert planar(x, [(2, 2)] * 2, vy=0).windows_ns == ()
    edge = planar(x, [(1, 1)] * 2, vy=0)
    assert edge.windows_ns == center and edge.forced_direction is None
    # y can reach an endpoint exactly when x reaches zero.
    assert planar(x, [(0, 0)] * 2).forced_direction is None
    # y starts and ends outside, but it is forced inside at the sole zero.
    y = [(-2, -2), (2, 2)]
    assert planar(x, y, vy=4).forced_direction == 1
    assert planar(x[::-1], y, vy=4).forced_direction == -1
    assert planar(x, y, vy=3).status == "inconsistent"
    assert planar(x, [None, (0, 0)]).status == "unobserved"
    assert planar([(0, 0)] * 2, y, vx=0, vy=4).windows_ns == ((S // 4, 3 * S // 4),)


def test_disjoint_time_support_is_not_joint_contact():
    # Normal zero at 1/4 s, tangent reaches the segment only at 1/2 s.
    assert planar([(-1, -1), (3, 3)], [(3, 3), (-1, -1)], 4, 4).windows_ns == ()
    result = planar([(1, 1)] * 3, [(0, 0)] * 3, vy=0)
    assert result.windows_ns == ((S // 2, S // 2), (3 * S // 2, 3 * S // 2))
    assert result.forced_direction is None


def test_segment_validation_and_alignment():
    x = [(0, 0)] * 2
    for segment in ((1, 1), (False, 2), (2, -1), (0, 10**12 + 1), [1, 2]):
        with pytest.raises(ValueError):
            planar(x, x, segment=segment)
    with pytest.raises(ValueError, match="Unaligned"):
        planar(x, x + [(0, 0)])


def test_product_support_against_enumerated_midpoints():
    # All relevant window endpoints lie on the half-second grid for V=2.
    # Enumerate admissible positions independently of interval sweeps.
    bands = [(-2, -2), (-1, -1), (0, 0), (1, 1), (1, 2)]

    def positions(a, b):
        triples = [
            (x, y, z)
            for x in range(a[0], a[1] + 1)
            for z in range(b[0], b[1] + 1)
            for y in range(x - 1, x + 2)
            if abs(y - z) <= 1
        ]
        return [set(row) for row in zip(*triples)]

    for a, b, c, d in product(bands, repeat=4):
        result = planar([a, b], [c, d])
        x, y = positions(a, b), positions(c, d)
        if not x or not y:
            assert result.status == "inconsistent"
            continue
        assert result.status == "bounded"
        for i in range(3):
            reachable = 0 in x[i] and bool(y[i] & {-1, 0, 1})
            assert any(l <= i * S // 2 <= r for l, r in result.windows_ns) == reachable
        strict = all(0 not in x[i] or y[i] == {0} for i in range(3))
        direction = 1 if a[1] < 0 < b[0] else -1 if b[1] < 0 < a[0] else None
        assert result.forced_direction == (direction if strict else None)
