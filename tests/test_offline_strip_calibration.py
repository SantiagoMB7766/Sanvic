from fractions import Fraction
from itertools import product

import pytest

from sanvic.offline_strip_calibration import calibrate_strip


CORNERS = ((10, 10), (30, 10), (30, 40), (10, 40))
DOMAIN = (0, 0, 50, 50)
ZERO = ((0, 0),)*4


def _projection(coeff, x, y):
    a, b, c, d, e, f = map(Fraction, coeff)
    return (a*x+b*y+c)/(d*x+e*y+f)


def test_exact_rectangular_calibration():
    result = calibrate_strip(CORNERS, ZERO, 160, 0, DOMAIN, other_error_mm=0)
    assert result.coefficients == (8, 0, -160, 0, 0, 1)
    assert result.coefficient_errors == (0,)*6
    assert result.error_mm == 0


def test_nonzero_uncertainty_bounds_rectangular_family():
    # 1/1024 is exact as binary64.
    e = 1/1024
    result = calibrate_strip(CORNERS, ((e,e),)*4, 160, e, DOMAIN, other_error_mm=0.25)
    eps = Fraction(e)
    for dx0, dx1, dy0, dy1, dw in product((-eps, 0, eps), repeat=5):
        left, right, width = 10+dx0, 30+dx1, 160+dw
        top, bottom = 10+dy0, 40+dy1
        assert top < bottom and right > left
        true = (width/(right-left), 0, -width*(right+left)/(2*(right-left)), 0, 0, 1)
        for n, c, u in zip(true, result.coefficients, result.coefficient_errors, strict=True):
            assert abs(n-Fraction(c)) <= Fraction(u)
        for x,y in product((0,25,50), repeat=2):
            assert abs(_projection(true,x,y)-_projection(result.coefficients,x,y)) <= Fraction(result.coefficient_error_mm)
    assert Fraction(result.error_mm) >= Fraction(result.coefficient_error_mm)+Fraction(1,4)


def test_zero_anchor_error_still_covers_binary_rounding():
    corners = ((10,10),(13,10),(13,40),(10,40))
    r = calibrate_strip(corners, ZERO, 1, 0, DOMAIN, other_error_mm=0)
    assert Fraction(r.coefficient_errors[0]) >= abs(Fraction(1,3)-Fraction(r.coefficients[0]))
    assert abs(_projection(r.coefficients,50,0)-Fraction(77,6)) <= Fraction(r.error_mm)


def test_projective_fit_anchor_values():
    corners = ((10,10),(30,12),(35,40),(8,40))
    result = calibrate_strip(corners,ZERO,160,0,DOMAIN,other_error_mm=0)
    for (x,y), target in zip(corners,(-80,80,80,-80),strict=True):
        assert abs(_projection(result.coefficients,x,y)-target) <= Fraction(result.error_mm)


@pytest.mark.parametrize('corners,errors,width,width_error,domain,other', [
    (CORNERS, ZERO, 160, 160, DOMAIN, 0),
    (CORNERS, ZERO, 160, 0, DOMAIN, -1),
    (CORNERS, ZERO, 160, 0, DOMAIN, float('nan')),
    (CORNERS, ((-1,0),)*4, 160, 0, DOMAIN, 0),
    (CORNERS, ((11,0),)*4, 160, 0, DOMAIN, 0),
    (CORNERS, ((1,1),)*4, 160, 1, DOMAIN, 0),
    (((10,10),(20,10),(30,10),(40,10)), ZERO, 160, 0, DOMAIN, 0),
    ((CORNERS[0],CORNERS[2],CORNERS[1],CORNERS[3]), ZERO,160,0,DOMAIN,0),
    (CORNERS, ZERO, True, 0, DOMAIN, 0),
    (CORNERS, ZERO, 160, 0, (0,0,0,50), 0),
    (CORNERS, ZERO, 160, 0, DOMAIN, 10**400),
])
def test_invalid_or_uncertifiable(corners,errors,width,width_error,domain,other):
    with pytest.raises(ValueError):
        calibrate_strip(corners,errors,width,width_error,domain,other_error_mm=other)


def test_perturbed_trapezoid_projective_family():
    corners = ((10, 10), (30, 10), (32, 40), (8, 40))
    e = 1/1024
    result = calibrate_strip(corners, ((e, e),)*4, 160, e, DOMAIN, other_error_mm=0)
    eps = Fraction(e)
    for dl0, dr0, dr1, dl1, dw in product((-eps, 0, eps), repeat=5):
        left0, right0, right1, left1 = 10+dl0, 30+dr0, 32+dr1, 8+dl1
        width = 160+dw
        # Independent analytic oracle: a horizontal cross-section has
        # linearly varying center and width along the trapezoid.
        slope = ((right1-left1)-(right0-left0))/30
        intercept = right0-left0-10*slope
        center_slope = ((right1+left1)-(right0+left0))/60
        center_intercept = (right0+left0)/2-10*center_slope
        true = (width/intercept, -width*center_slope/intercept,
                -width*center_intercept/intercept, 0, slope/intercept, 1)
        for n,c,u in zip(true,result.coefficients,result.coefficient_errors,strict=True):
            assert abs(n-Fraction(c)) <= Fraction(u)
        for x,y in product((0,25,50),repeat=2):
            assert abs(_projection(true,x,y)-_projection(result.coefficients,x,y)) <= Fraction(result.error_mm)
