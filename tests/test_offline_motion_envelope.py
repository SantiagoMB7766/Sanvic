from fractions import Fraction as Q
from random import Random

import pytest

from sanvic.offline_motion_envelope import MotionEnvelope, MotionSample, global_motion_envelope


NS = 1_000_000_000


def _rows(*bands):
    return tuple(MotionSample(i, i*NS, b) for i, b in enumerate(bands))


def test_global_constraints_exclude_a_locally_possible_touch():
    rows = _rows((-10, -10), (-100, 0), (-100, -100))
    full = global_motion_envelope(rows, speed_um_s=50, max_gap_ns=NS)
    local = global_motion_envelope(rows[:2], speed_um_s=50, max_gap_ns=NS)
    assert local.maximum_um == 20
    assert full == MotionEnvelope('bounded', Q(-105), Q(-5))
    assert global_motion_envelope(rows, speed_um_s=60, max_gap_ns=NS).maximum_um == 5


def test_nonlocal_inconsistency_and_exact_tangency():
    rows = _rows((0, 0), (0, 100), (100, 100))
    for pair in (rows[:2], rows[1:]):
        assert global_motion_envelope(pair, speed_um_s=40, max_gap_ns=NS).status == 'bounded'
    assert global_motion_envelope(rows, speed_um_s=40, max_gap_ns=NS) == MotionEnvelope('inconsistent')
    touch = _rows((-30, -30), (-10, -10))
    assert global_motion_envelope(touch, speed_um_s=40, max_gap_ns=NS).maximum_um == 0
    assert global_motion_envelope(touch, speed_um_s=39, max_gap_ns=NS).maximum_um == Q(-1, 2)
    still = _rows((-5, 3), (-2, 4), (-3, 0))
    assert global_motion_envelope(still, speed_um_s=0, max_gap_ns=NS) == MotionEnvelope('bounded', Q(-2), Q(0))


def _oracle(rows, speed):
    # Independent all-cone evaluation at all breakpoints of the affine
    # cones, with exact time arithmetic. No propagation or gap formula.
    times = [Q(row.timestamp_ns, NS) for row in rows]
    lower = [row.bounds_um[0] for row in rows]
    upper = [row.bounds_um[1] for row in rows]

    def bounds(t):
        return (max(a-speed*abs(t-s) for a, s in zip(lower, times)),
                min(b+speed*abs(t-s) for b, s in zip(upper, times)))

    if any(a > b for a, b in map(bounds, times)):
        return MotionEnvelope('inconsistent')
    points = set(times)
    if speed:
        for i, a in enumerate(times):
            for j in range(i+1, len(times)):
                b = times[j]
                for values, sign in ((lower, -1), (upper, 1)):
                    t = (a+b)/2 + Q(values[j]-values[i], 2*speed*sign)
                    if a <= t <= b:
                        points.add(t)
    values = list(map(bounds, points))
    return MotionEnvelope('bounded', min(a for a, _ in values), max(b for _, b in values))


def test_exact_random_cones_and_monotonicity():
    rng = Random(397)
    for _ in range(400):
        n = rng.randint(2, 8)
        speed = rng.randint(0, 100)
        now = 2**53 + rng.randint(0, 100)
        rows = []
        for i in range(n):
            lo = rng.randint(-100, 100)
            rows.append(MotionSample(i, now, (lo, lo+rng.randint(0, 80))))
            now += rng.randint(1, NS)
        rows = tuple(rows)
        got = global_motion_envelope(rows, speed_um_s=speed, max_gap_ns=NS)
        assert got == _oracle(rows, speed)
        widened = global_motion_envelope(rows, speed_um_s=speed+20, max_gap_ns=NS)
        if got.status == 'bounded':
            assert widened.status == 'bounded'
            assert widened.minimum_um <= got.minimum_um <= got.maximum_um <= widened.maximum_um


def test_loss_gap_and_malformed_tail_are_not_negative_evidence():
    assert global_motion_envelope(_rows((-2, -1), None), speed_um_s=0, max_gap_ns=NS).status == 'unobserved'
    assert global_motion_envelope(_rows((-2, -1), (-2, -1)), speed_um_s=0, max_gap_ns=NS-1).status == 'unobserved'
    rows = (MotionSample(3, 0, (-2, -1)), MotionSample(5, 1, (-2, -1)))
    assert global_motion_envelope(rows, speed_um_s=0, max_gap_ns=NS).status == 'unobserved'
    for rows in (_rows(None, (1, -1)), _rows((True, 1), (1, 1)),
                 (MotionSample(0, 1, None), MotionSample(1, 1, None))):
        with pytest.raises(ValueError):
            global_motion_envelope(rows, speed_um_s=0, max_gap_ns=NS)
    for speed in (-1, True, 0.1):
        with pytest.raises(ValueError):
            global_motion_envelope(_rows((0, 0), (0, 0)), speed_um_s=speed, max_gap_ns=NS)


def test_maximum_schedule_and_exact_large_pts():
    rows = tuple(MotionSample(i, 2**53+i, (-1, -1)) for i in range(4096))
    got = global_motion_envelope(rows, speed_um_s=1, max_gap_ns=1)
    assert got == MotionEnvelope('bounded', Q(-2*NS-1, 2*NS), Q(-2*NS+1, 2*NS))
    with pytest.raises(ValueError):
        global_motion_envelope(rows+(MotionSample(4096, 2**53+4096, (-1, -1)),),
                               speed_um_s=1, max_gap_ns=1)
