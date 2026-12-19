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


class RotatedRadiiTests(TestCase):
    def test_alignment_and_critical_angle(self):
        from sanvic.offline_material_support import rotated_radii as radii
        self.assertEqual(radii((3, 4), sin_cap=(0, 1)), (3, 4))
        self.assertEqual(radii((30, 40), sin_cap=(3, 5)), (48, 50))
        self.assertEqual(radii((30, 40), sin_cap=(4, 5)), (50, 50))
        self.assertEqual(radii((1, 1), sin_cap=(1, 1)), (2, 2))
        self.assertEqual(radii((0, 0), sin_cap=(1, 2)), (0, 0))
        self.assertEqual(radii((0, 10**12), sin_cap=(1, 10**12)), (1, 10**12))

    def test_rational_rotations_and_monotonicity(self):
        from sanvic.offline_material_support import rotated_radii as radii
        for a, b in product((0, 1, 37, 1000), repeat=2):
            last = (a, b)
            for i in range(41):
                # Rational parametrization of the unit circle.
                p, c, q = 80*i, 1600-i*i, 1600+i*i
                x, y = radii((a, b), sin_cap=(p, q))
                self.assertGreaterEqual(x*q, a*c + b*p)
                self.assertGreaterEqual(y*q, b*c + a*p)
                self.assertTrue(x >= last[0] and y >= last[1])
                last = x, y

    def test_reject_invalid_bounds(self):
        from sanvic.offline_material_support import rotated_radii as radii
        for bad in ((1, 0), (False, 1), (2, 1), (-1, 3), (0, 10**12+1)):
            with self.assertRaises(ValueError):
                radii((1, 2), sin_cap=bad)
        with self.assertRaises(ValueError):
            radii((10**12, 10**12), sin_cap=(1, 1))


class CylinderTests(TestCase):
    def test_vertical_tilt_and_unrestricted(self):
        from sanvic.offline_material_support import cylinder_radii
        for cap, radius in [((0, 1), 30), ((3, 5), 48), ((4, 5), 50), ((1, 1), 50)]:
            self.assertEqual(cylinder_radii(30, 40, tilt_sine=cap), (radius, radius))
        with self.assertRaises(ValueError):
            cylinder_radii(30, 40, tilt_sine=(2, 1))
