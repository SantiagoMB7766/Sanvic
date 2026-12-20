from fractions import Fraction
from unittest import TestCase
from unittest.mock import patch

from sanvic.offline_calibration_floor import (
    CalibrationWitness,
    calibration_witness,
    excludes_circle_or_line,
)

SQUARE = ((0, 0, 0, 0), (100, 0, 100, 0), (100, 100, 100, 100), (0, 100, 0, 100))


def solve(points, error=0):
    return calibration_witness(points, image_max_mpx=(100, 100), error_um=error)


class CalibrationTests(TestCase):
    def test_exact_perspective_signed_coordinates(self):
        points = ((0, 0, -30, -12), (100, 0, 35, -6), (0, 100, -30, 108),
                  (100, 100, 35, 54), (30, 10, 0, 0))
        expected = (1, 0, -30, 0, Fraction(6, 5), -12, Fraction(1, 100), 0, 1)
        self.assertEqual(solve(points).matrix, expected)
        self.assertEqual(solve(points[::-1]).matrix, expected)

    def test_inclusive_limit_and_independent_contradiction(self):
        # The same centre cannot map within one unit of both 0 and 4.
        points = SQUARE + ((0, 0, 4, 0),)
        proof = solve(points, 1).contradiction
        self.assertEqual(len(proof), 4*len(points))
        self.assertGreaterEqual(min(proof), 0)
        # Reconstruct a linear combination of projection inequalities.
        combined = [0]*9
        weights = iter(proof)
        for x, y, X, Y in points:
            for axis, target in enumerate((X, Y)):
                lower, upper = next(weights), next(weights)
                for j, v in enumerate((x, y, 1)):
                    combined[3*axis+j] += v*(lower-upper)
                    combined[6+j] += v*((target+1)*upper-(target-1)*lower)
        self.assertEqual(combined[:8], [0]*8)
        self.assertLess(combined[8], 0)
        self.assertTrue(solve(points, 2).matrix)

    def test_non_collinear_targets_exclude_collinear_inputs(self):
        self.assertTrue(solve(SQUARE + ((50, 0, 50, 3),), 1).contradiction)

    def test_degenerate_candidate_and_pole_are_unknown(self):
        self.assertEqual(solve(((0, 0, 0, 0),)*4), CalibrationWitness())
        # Exact on the observed square but pole at x=80 inside the image.
        local = ((0, 0, 0, 0), (40, 0, 80, 0), (0, 40, 0, 40), (40, 40, 80, 80))
        self.assertEqual(solve(local), CalibrationWitness())

    def test_reject_bad_inputs_and_corrupt_witnesses(self):
        for points, error in ((SQUARE[:3], 0), (SQUARE*5, 0), (SQUARE, True), (SQUARE, -1),
                              (SQUARE+((0, 101, 0, 0),), 1), (SQUARE+((0, 0, 0, 1.2),), 1)):
            with self.subTest(error=error), self.assertRaises(ValueError):
                solve(points, error)
        for false_result in (((), (0,)*16), ((1, 0, 1, 0, 1, 0, 0, 0), ())):
            with patch("sanvic.offline_calibration_floor._feasibility", return_value=false_result):
                with self.assertRaises(ArithmeticError):
                    solve(SQUARE)

    def test_isolate_tangential_contradiction(self):
        points = SQUARE + ((0, 0, 0, 6),)
        args = dict(image_max_mpx=(100, 100), error_um=0)
        x = calibration_witness(points, axis="x", **args)
        y = calibration_witness(points, axis="y", **args)
        self.assertEqual(len(x.matrix), 6)
        self.assertEqual(len(y.contradiction), 10)
        self.assertTrue(calibration_witness(points, **args).contradiction)
        with self.assertRaises(ValueError):
            calibration_witness(points, axis="z", **args)


class GridTests(TestCase):
    def test_exact_axis_ties_and_diagonal(self):
        from sanvic.offline_calibration_floor import line_correction_mpx as radius

        self.assertEqual(radius(((1, 4), (1, 4), (1, 9))), 0)
        self.assertEqual(radius(((0, 0), (4, 4), (2, 3))), Fraction(1, 4))
        self.assertEqual(radius(((0, 0), (10, 0), (5, 3))), Fraction(3, 2))
        self.assertEqual(radius(((0, 2), (3, 2), (0, 5), (3, 5))), Fraction(3, 2))

    def test_inverse_inputs_and_inclusive_image_tolerance(self):
        from sanvic.offline_calibration_floor import image_calibration_witness as inverse

        points = tuple((x*2, y*3, X, Y) for x, y, X, Y in SQUARE)
        options = dict(plane_max_um=(100, 100))
        self.assertEqual(inverse(points, error_mpx=0, **options).matrix,
                         (2, 0, 0, 0, 3, 0, 0, 0, 1))
        conflict = points+((0, 6, 0, 0),)
        self.assertTrue(inverse(conflict, error_mpx=2, **options).contradiction)
        self.assertTrue(inverse(conflict, error_mpx=3, **options).matrix)

    def test_invalid_groups(self):
        from sanvic.offline_calibration_floor import image_calibration_witness, line_correction_mpx

        for points in (((0, 0),)*2, ((1, 0),)*17, ((True, 1),)*4, ((0, -1),)*3):
            with self.assertRaises(ValueError):
                line_correction_mpx(points)
        with self.assertRaises(ValueError):
            image_calibration_witness(SQUARE, plane_max_um=(99, 99), error_mpx=0)


class CircleExclusionTests(TestCase):
    def test_exact_circle_line_and_repetitions(self):
        for points in (
            ((0, 5), (2, 1), (10, 5), (5, 10)),
            ((0, 2), (1, 4), (3, 8), (9, 20)),
            ((0, 0), (0, 0), (1, 3), (6, 8)),
        ):
            for radius in (0, 1, 100):
                self.assertFalse(excludes_circle_or_line(points, error_mpx=radius))

    def test_inside_outside_order_and_translation(self):
        from itertools import permutations

        for last in ((6, 6), (19, 17)):
            for points in permutations(((0, 0), (12, 0), (0, 12), last)):
                shifted = tuple((10**8-20+x, 10**8-20+y) for x, y in points)
                self.assertTrue(excludes_circle_or_line(shifted, error_mpx=1))

    def test_closed_boxes_touch_a_circle_at_corners(self):
        # Move the first and last points out, the middle two in.
        # All four can return to the corners of a square at radius 2.
        points = ((8, 8), (28, 12), (12, 28), (32, 32))
        self.assertTrue(excludes_circle_or_line(points, error_mpx=1))
        self.assertFalse(excludes_circle_or_line(points, error_mpx=2))

    def test_interior_square_is_possible(self):
        points = ((6, 5), (15, 6), (4, 15), (16, 15))
        self.assertFalse(excludes_circle_or_line(points, error_mpx=2))

    def test_reject_invalid_bounds_and_shape(self):
        points = ((0, 0), (1, 0), (1, 1), (0, 1))
        for bad in (True, -1, 1.0, 10**8+1):
            with self.assertRaises(ValueError):
                excludes_circle_or_line(points, error_mpx=bad)
            with self.assertRaises(ValueError):
                excludes_circle_or_line((*points[:3], (bad, 1)), error_mpx=0)
        for group in (points[:3], list(points), (*points[:3], (1,))):
            with self.assertRaises(ValueError):
                excludes_circle_or_line(group, error_mpx=0)
