from itertools import product
from unittest import TestCase

from sanvic.offline_motion_envelope import MotionSample
from sanvic.offline_speed_sensitivity import SpeedSensitivity, tangent_sensitivity

S = 10**9


def rows(*points):
    return tuple(MotionSample(i, i*S, None if x is None else (x, x))
                 for i, x in enumerate(points))


def solve(x, y, vx=2, h=1, cap=100):
    return tangent_sensitivity(rows(*x), rows(*y), segment_um=(-h, h),
                               normal_speed_um_s=vx, search_limit_um_s=cap, max_gap_ns=S)


class SensitivityTests(TestCase):
    def test_exact_crossing_time_against_closed_form(self):
        # Tight normal speed forces t=a/(a+b). A tent from y=0 to either
        # endpoint and back needs speed h/min(t,1-t). Equality loses strictness.
        for a, b, h, sign in product(range(1, 6), range(1, 6), range(1, 5), (-1, 1)):
            d = min(a, b)
            escape = (h*(a+b) + d-1)//d
            self.assertEqual(solve((-sign*a, sign*b), (0, 0), a+b, h),
                             SpeedSensitivity("bounded", 0, escape, sign))

    def test_feasibility_and_censoring(self):
        x = (-1, 1)
        self.assertEqual(solve(x, (-2, 2), cap=3), SpeedSensitivity("inconsistent"))
        self.assertEqual(solve(x, (-2, 2), cap=5), SpeedSensitivity("bounded", 4, None, 1))
        self.assertEqual(solve(x, (-2, 2), cap=6), SpeedSensitivity("bounded", 4, 6, 1))
        self.assertEqual(solve(x, (1, 1), cap=0), SpeedSensitivity("bounded", 0, 0))
        self.assertEqual(solve(x, (None, 1)), SpeedSensitivity("unobserved"))
        self.assertEqual(solve(x, (0, 0), vx=1), SpeedSensitivity("inconsistent"))
        self.assertEqual(solve((0, 1), (0, 0)), SpeedSensitivity("bounded", 0, 0))
        with self.assertRaises(ValueError):
            solve(x, (0, 0), cap=True)

    def test_interior_sample_changes_support(self):
        self.assertEqual(solve((-1, 0, 1), (0, 0, 0), vx=1, cap=10**12),
                         SpeedSensitivity("bounded", 0, None, 1))
