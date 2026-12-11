"""Independent exact reference for the scaled-integer corner kernel."""

import random
import struct
from fractions import Fraction
from math import isfinite, nextafter

import pytest

from sanvic.offline_plane_projection import PlaneProjection


def _reference(coefficients, region, error):
    a, b, c, d, e, f = map(Fraction, coefficients)
    x0, y0, x1, y1 = map(Fraction, region)
    values = [(a*x+b*y+c)/(d*x+e*y+f) for x in (x0, x1) for y in (y0, y1)]
    lo, hi = min(values)-Fraction(error), max(values)+Fraction(error)
    try:
        left, right = float(lo), float(hi)
    except OverflowError:
        return None
    if Fraction(left) > lo:
        left = nextafter(left, -float('inf'))
    if Fraction(right) < hi:
        right = nextafter(right, float('inf'))
    return (left, right) if isfinite(left) and isfinite(right) else None


def _bits(interval):
    return None if interval is None else struct.pack('!dd', *interval)


@pytest.mark.parametrize('seed', [11, 48, 57, 245, 251])
def test_scaled_projection_matches_exact_reference(seed):
    rng = random.Random(seed)
    domain = (0, 0, 1280, 720)
    for i in range(512):
        a, b, c = (rng.uniform(-100, 100) for _ in range(3))
        d, e = (rng.uniform(-.002, .002) for _ in range(2))
        f = 1+abs(d)*domain[2]+abs(e)*domain[3]
        coeff = (a, b, c, d, e, f)
        error = rng.random() if i % 3 else 0
        x0, x1 = sorted(rng.uniform(0, domain[2]) for _ in range(2))
        y0, y1 = sorted(rng.uniform(0, domain[3]) for _ in range(2))
        region = (x0, y0, x0 if i % 7 == 0 else x1, y0 if i % 11 == 0 else y1)
        result = PlaneProjection(coeff, domain, error).project_interval(region)
        assert _bits(result) == _bits(_reference(coeff, region, error))


@pytest.mark.parametrize('coeff,domain,region,error', [
    ((1, -1, 0, 0, 0, 1), (0, 0, 2**54, 2**54),
     (2**53+1, 2**53, 2**53+3, 2**53+2), 0),
    ((5e-324, -5e-324, 1e-300, 0, 0, 1e308), (0, 0, 1, 1),
     (5e-324, 0, 1e-300, 1), 0),
    ((-1e308, 1e308, 1, 0, 0, 1e308), (0, 0, 1e308, 1e308),
     (1e308, 1e308, 1e308, 1e308), 5e-324),
    ((1e308, 0, 0, 0, 0, 1), (0, 0, 4, 4), (2, 0, 3, 0), 0),
    ((1, -1, 0, -1, 0, 2), (0, 0, 1.9999999999999998, 2),
     (1.9999999999999996, 1, 1.9999999999999998, 2), .01),
    ((0, 0, -5e-324, 0, 0, 1e308), (0, 0, 1, 1), (0, 0, 1, 1), 0),
])
def test_scaled_projection_extreme_magnitudes(coeff, domain, region, error):
    result = PlaneProjection(coeff, domain, error).project_interval(region)
    assert _bits(result) == _bits(_reference(coeff, region, error))


def test_scaled_projection_keeps_calibration_boundary():
    projection = PlaneProjection((1, 2, 3, -.01, .02, 2), (1, 2, 10, 20), .25)
    assert projection.project_interval((1, 2, 10, 20)) is not None
    assert projection.project_interval((nextafter(1., 0.), 2, 10, 20)) is None
    with pytest.raises(ValueError):
        projection.project_interval((1, 2, float('nan'), 20))
