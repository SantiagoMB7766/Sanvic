from fractions import Fraction
from itertools import product
from math import ceil, floor, inf, nan
from unittest import TestCase

from sanvic.offline_material_support import material_support
from sanvic.offline_metric_bands import metric_bands
from sanvic.offline_motion_envelope import MotionSample

BASE = dict(domain=(0, 0, 10, 10), homography=(1, 0, -5, 0, 1, -5, 0, 0, 1),
            errors=(0,)*9, camera_foot_um=(-2, -1, 2, 1), camera_height_um=(10, 12),
            reference_height_um=(0, 0))


class MetricBandsTests(TestCase):
    def test_independent_vertex_oracle(self):
        h = (4, -3, 1, -2, 5, -4, 2, -1, 17)
        e = (1, 2, 3, 1, 1, 2, 1, 1, 2)
        actual = metric_bands((1, 2, 7, 6), **(BASE | dict(
            homography=h, errors=e, reference_height_um=(1, 8))))
        for i in range(2):
            values = []
            for signs in product((-1, 1), repeat=6):
                a, b, c, d, f, g = (h[k]+s*e[k] for k, s in zip(
                    (3*i, 3*i+1, 3*i+2, 6, 7, 8), signs, strict=True))
                for x, y, z, height, foot in product(
                        (1, 7), (2, 6), (1, 8), (10, 12), BASE["camera_foot_um"][i::2]):
                    den = d*x+f*y+g
                    values.append(Fraction((height-z)*(a*x+b*y+c)+z*foot*den, height*den))
            self.assertEqual(actual[i], (floor(min(values)), ceil(max(values))))

    def test_sub_ulp_signed_rounding(self):
        h = (0, 0, -1, 0, 0, 1, 0, 0, 1)
        self.assertEqual(metric_bands((0,)*4, **(BASE | dict(
            homography=h, errors=(0,)*8+(2**-60,)))), ((-2, 0), (0, 2)))

    def test_material_segment_and_loss_of_certainty(self):
        def solve(z, width=2):
            pairs = [metric_bands((x, 5, x, 5), **(BASE | dict(reference_height_um=(0, z))))
                     for x in (3, 7)]
            normal, tangent = (tuple(MotionSample(j, j*10**9, band)
                                     for j, band in enumerate(axis)) for axis in zip(*pairs))
            return material_support(normal, tangent, segment_um=(-width, width), radii_um=(1, 1),
                                    normal_speed_um_s=4, tangent_speed_um_s=0, max_gap_ns=10**9)

        self.assertIsNone(solve(0, width=1).forced_direction)
        self.assertEqual(solve(0).forced_direction, 1)
        self.assertIsNone(solve(5).forced_direction)

    def test_reject_invalid_bounds(self):
        for change in (dict(domain=(1, 0, 5, 5)), dict(errors=(0,)*8+(1,)),
                       dict(errors=(-1,)*9), dict(camera_foot_um=(1, 0, -1, 1)),
                       dict(reference_height_um=(0, 10)), dict(camera_height_um=(9, 8)),
                       dict(camera_height_um=(1, inf)), dict(errors=(nan,)*9),
                       dict(homography=(True,)*9), dict(homography=(1,)*8),
                       dict(homography=(1, 0, 10**12, 0, 1, 0, 0, 0, 1)),
                       dict(homography=(1, 0, 0, 0, 1, 0, -1, 0, 3))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                metric_bands((0, 0, 3, 3), **(BASE | change))
