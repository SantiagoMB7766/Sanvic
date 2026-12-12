"""Independent exact perturbation checks; generated coefficients only."""

from fractions import Fraction as F
from itertools import product
import random

import pytest

from sanvic.offline_projection_bound import coefficient_error_bound
from sanvic.offline_projection_certificate import coefficient_error_certificate


def _ratio(c, x, y):
    return (c[0]*x+c[1]*y+c[2])/(c[3]*x+c[4]*y+c[5])


def _worst_at(c, err, x, y):
    nominal = _ratio(c, x, y)
    return max(abs(_ratio(tuple(v+s*h for v, s, h in zip(c, signs, err, strict=True)),
                          x, y)-nominal) for signs in product((-1, 1), repeat=6))


def test_constant_and_zero_error():
    c = (0, 0, 2, 0, 0, 4)
    for depth in range(5):
        result = coefficient_error_certificate(c, (0, 0, 1, 0, 0, 0), (0, 0, 8, 8), depth=depth)
        assert (result.lower_mm, result.upper_mm) == (.25, .25)
        assert result.cells == 4**depth and result.depth == depth
        zero = coefficient_error_certificate(c, (0,)*6, (0, 0, 8, 8), depth=depth)
        assert zero.lower_mm == zero.upper_mm == 0


@pytest.mark.parametrize('seed', range(12))
def test_exact_perturbations_and_nested_bounds(seed):
    rng = random.Random(seed)
    c = tuple(rng.randint(-8, 8)/8 for _ in range(3)) + (
        rng.randint(-2, 3)/16, rng.randint(-2, 3)/16, 8.)
    err = tuple(rng.randint(0, 4)/64 for _ in range(6))
    domain = (0.25, 0.5, 5., 7.)
    results = [coefficient_error_certificate(c, err, domain, depth=d) for d in range(5)]
    assert results[0].upper_mm == coefficient_error_bound(c, err, domain)
    for a, b in zip(results, results[1:]):
        assert 0 <= a.lower_mm <= b.lower_mm <= b.upper_mm <= a.upper_mm
    cf, ef = tuple(map(F, c)), tuple(map(F, err))
    x0, y0, x1, y1 = map(F, domain)
    # Independent exhaustive enumeration of all 64 coefficient corners at
    # 25 spatial points off the dyadic grid as well as a witness grid.
    sampled = [_worst_at(cf, ef, x0+(x1-x0)*F(i, 6), y0+(y1-y0)*F(j, 6))
               for i, j in product(range(1, 6), repeat=2)]
    witnesses = [_worst_at(cf, ef, x0+(x1-x0)*F(i, 4), y0+(y1-y0)*F(j, 4))
                 for i, j in product(range(5), repeat=2)]
    for result in results:
        assert max(sampled) <= F(result.upper_mm)
    assert F(results[2].lower_mm) <= max(witnesses) <= F(results[2].upper_mm)


def test_strict_improvement_and_exact_witness():
    # N=x, Q=1+x, En=x/8. Worst error x/(8*(1+x)) is increasing.
    c, err, domain = (1, 0, 0, 1, 0, 1), (.125, 0, 0, 0, 0, 0), (0, 0, 8, 4)
    results = [coefficient_error_certificate(c, err, domain, depth=d) for d in range(5)]
    exact = F(1, 9)
    assert results[0].upper_mm == 1
    assert F(results[-1].lower_mm) <= exact <= F(results[-1].upper_mm)
    assert results[-1].upper_mm < .12
    assert results[-1].lower_mm == results[0].lower_mm


@pytest.mark.parametrize('depth', [-1, 5, True, 2.0, None])
def test_invalid_depth(depth):
    with pytest.raises(ValueError):
        coefficient_error_certificate((1, 0, 0, 0, 0, 1), (0,)*6, (0, 0, 1, 1), depth=depth)


@pytest.mark.parametrize('c,err,domain', [
    ((1, 0, 0, -1, 0, 1), (0,)*6, (0, 0, 1, 1)),
    ((1, 0, 0, 0, 0, 1), (0, 0, 0, 0, 0, 1), (0, 0, 1, 1)),
    ((1, 0, 0, 0, 0, 1), (-1, 0, 0, 0, 0, 0), (0, 0, 1, 1)),
    ((1, 0, 0, 0, 0, 1), (0,)*6, (-1, 0, 1, 1)),
    ((1, 0, 0, 0, 0, 1), (0,)*6, (0, 0, 0, 1)),
    ((float('nan'), 0, 0, 0, 0, 1), (0,)*6, (0, 0, 1, 1)),
    ((True, 0, 0, 0, 0, 1), (0,)*6, (0, 0, 1, 1)),
    ((10**400, 0, 0, 0, 0, 1), (0,)*6, (0, 0, 1, 1)),
    ((1e308, 0, 0, 0, 0, 1e-300), (1e308, 0, 0, 0, 0, 0), (0, 0, 1, 1)),
])
def test_invalid_profile(c, err, domain):
    with pytest.raises(ValueError):
        coefficient_error_certificate(c, err, domain)


def test_subnormal_outward_rounding():
    tiny = float.fromhex('0x0.0000000000001p-1022')
    result = coefficient_error_certificate((0, 0, 0, 0, 0, 2),
                                           (0, 0, tiny, 0, 0, 0), (0, 0, 1, 1))
    assert result.lower_mm == 0 and result.upper_mm == tiny
