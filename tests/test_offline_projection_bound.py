from fractions import Fraction
from itertools import product
import math

import pytest

from sanvic.offline_projection_bound import coefficient_error_bound


DOMAIN = (0, 0, 10, 20)
COEFFICIENTS = (2, -1, 3, 0.1, 0.05, 2)


def _project(coefficients, x, y):
    a, b, c, d, e, f = map(Fraction, coefficients)
    return (a*x + b*y + c)/(d*x + e*y + f)


def test_zero_uncertainty():
    assert coefficient_error_bound(COEFFICIENTS, (0,)*6, DOMAIN) == 0


def test_exact_constant_denominator_bound():
    bound = coefficient_error_bound((2, 0, 0, 0, 0, 1), (0.25, 0, 0, 0, 0, 0), DOMAIN)
    assert bound == 2.5


def test_outward_rounding():
    bound = coefficient_error_bound((0, 0, 1, 0, 0, 3), (0, 0, 1, 0, 0, 0), DOMAIN)
    assert Fraction(bound) >= Fraction(1, 3)
    assert Fraction(math.nextafter(bound, 0)) < Fraction(1, 3)


def test_contains_perturbation_vertices_and_interior():
    errors = (0.125, 0.0625, 0.25, 0.015625, 0.0078125, 0.125)
    bound = Fraction(coefficient_error_bound(COEFFICIENTS, errors, DOMAIN))
    nominal = tuple(map(Fraction, COEFFICIENTS))
    for signs in product((-1, 0, 1), repeat=6):
        perturbed = tuple(v + s*Fraction(e) for v, s, e in zip(nominal, signs, errors, strict=True))
        for x, y in product((0, 5, 10), (0, 10, 20)):
            assert abs(_project(perturbed, x, y) - _project(nominal, x, y)) <= bound


def test_positive_denominator_despite_large_global_error():
    # q and its uncertainty both grow with x: using min(q)-max(error)
    # would falsely reject this well-defined family.
    assert math.isfinite(coefficient_error_bound((1, 0, 0, 2, 0, 1), (0, 0, 0, 1, 0, 0), DOMAIN))


@pytest.mark.parametrize('coefficients,errors,domain', [
    (COEFFICIENTS, (0, 0, 0, 0, 0, 2), DOMAIN),
    ((1, 0, 0, -1, 0, 5), (0,)*6, DOMAIN),
    (COEFFICIENTS, (-1, 0, 0, 0, 0, 0), DOMAIN),
    (COEFFICIENTS, (0,)*6, (0, 0, 0, 20)),
    (COEFFICIENTS, (0,)*6, (-1, 0, 10, 20)),
    (COEFFICIENTS, (0,)*6, (0, 0, 10, float('nan'))),
    (COEFFICIENTS, (False, 0, 0, 0, 0, 0), DOMAIN),
    (COEFFICIENTS, (0,)*5, DOMAIN),
    ((0, 0, 1, 0, 0, 5e-324), (0, 0, 1, 0, 0, 0), DOMAIN),
])
def test_invalid_or_unrepresentable_bound(coefficients, errors, domain):
    with pytest.raises(ValueError):
        coefficient_error_bound(coefficients, errors, domain)
