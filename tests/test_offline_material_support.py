from fractions import Fraction
from itertools import product
from unittest import TestCase

from sanvic.offline_material_support import material_support
from sanvic.offline_motion_envelope import MotionSample

S = 10**9


def rows(*xs):
    return tuple(MotionSample(i, i*S, None if x is None else (x, x)) for i, x in enumerate(xs))


def solve(xs, ys, radii, vx=4, vy=0):
    return material_support(rows(*xs), rows(*ys), radii_um=radii,
                            segment_um=(-3, 3), normal_speed_um_s=vx,
                            tangent_speed_um_s=vy, max_gap_ns=S)


class MaterialTests(TestCase):
    def test_tight_affine_reference_oracle(self):
        for d, y, rx, ry, sign in product(range(1, 5), range(-5, 6), range(5), range(5), (-1, 1)):
            out = solve((-d*sign, d*sign), (y, y), (rx, ry), 2*d)
            lo = Fraction(S*max(0, d-rx), 2*d)
            expected = ((lo, S-lo),) if abs(y) <= 3+ry else ()
            self.assertEqual(out.windows_ns, expected)
            self.assertEqual(out.forced_direction, sign if d > rx and abs(y)+ry < 3 else None)

    def test_near_axis_can_escape_when_reference_zero_cannot(self):
        # y rises from 0 to 4. At t=1/2 it is strictly inside.
        # At t=3/4 a point with x offset -1 can touch the endpoint.
        self.assertEqual(solve((-2, 2), (0, 4), (0, 0), vy=4).forced_direction, 1)
        out = solve((-2, 2), (0, 4), (1, 0), vy=4)
        self.assertEqual(out.windows_ns, ((S//4, 3*S//4),))
        self.assertIsNone(out.forced_direction)

    def test_reference_can_miss_while_material_touches(self):
        self.assertEqual(solve((1, 1), (4, 4), (1, 1), vx=0).windows_ns, ((0, S),))
        self.assertEqual(solve((1, 1), (4, 4), (0, 1), vx=0).windows_ns, ())

    def test_quality_gates(self):
        self.assertEqual(solve((None, 2), (0, 0), (1, 1)).status, "unobserved")
        self.assertEqual(solve((-3, 3), (0, 0), (1, 1)).status, "inconsistent")
        for r in ((True, 1), (-1, 0), (0, 10**12+1), (1,), [1, 2]):
            with self.assertRaises(ValueError):
                solve((-2, 2), (0, 0), r)
