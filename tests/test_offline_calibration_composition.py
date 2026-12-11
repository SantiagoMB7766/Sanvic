"""Regression of the numerical calibration/projection interface only."""

from fractions import Fraction
from itertools import product

import pytest

from sanvic.offline_plane_projection import PlaneProjection
from sanvic.offline_strip_calibration import calibrate_strip


@pytest.mark.parametrize('corners', [
    ((10, 10), (30, 10), (30, 40), (10, 40)),
    ((10, 10), (30, 10), (32, 40), (8, 40)),
])
def test_calibration_parameters_preserve_interval_containment(corners):
    error = Fraction(1, 1024)
    result = calibrate_strip(corners, ((float(error), 0),)*4, 160, float(error),
                             (0, 0, 50, 50), other_error_mm=0.25)
    projection = PlaneProjection(result.coefficients, result.domain, result.error_mm)
    for rect in ((0, 0, 50, 50), (12, 14, 24, 31), (20, 20, 20, 20)):
        lower, upper = projection.project_interval(rect)
        x0, y0, x1, y1 = map(Fraction, rect)
        for signs in product((-1, 1), repeat=5):
            left0, right0, right1, left1 = [
                x + s*error for (x, _), s in zip(corners, signs[:4], strict=True)
            ]
            width = 160 + signs[4]*error
            # Independent analytic cross-sections of a trapezoid.
            for x, y in product((x0, (x0+x1)/2, x1), (y0, (y0+y1)/2, y1)):
                t = (y-10)/30
                left = left0 + t*(left1-left0)
                right = right0 + t*(right1-right0)
                metric = width*(x-(left+right)/2)/(right-left)
                assert Fraction(lower) <= metric-Fraction(1, 4)
                assert metric+Fraction(1, 4) <= Fraction(upper)


def test_composed_projection_does_not_extrapolate():
    result = calibrate_strip(((10, 10), (30, 10), (30, 40), (10, 40)),
                             ((0, 0),)*4, 160, 0, (5, 5, 45, 45), other_error_mm=0)
    projection = PlaneProjection(result.coefficients, result.domain, result.error_mm)
    assert projection.project_interval((10, 10, 30, 40)) == (-80, 80)
    assert projection.project_interval((4, 5, 20, 20)) is None
    assert projection.project_interval((5, 5, 46, 45)) is None
