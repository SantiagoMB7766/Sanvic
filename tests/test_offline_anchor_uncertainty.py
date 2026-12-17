from fractions import Fraction as F
from itertools import product

import pytest

from sanvic.offline_anchor_uncertainty import componentwise_radius


def _matrix(rows):
    return tuple(tuple(F(v) for v in row) for row in rows)


def test_diagonal_exact():
    assert componentwise_radius(_matrix(((1, 0), (0, 1))),
                                _matrix(((F(1, 4), 0), (0, F(1, 2)))),
                                (F(2), F(-3))) == (F(2, 3), F(3))


def test_weighted_witness_accepts_large_row_sum():
    # Nilpotent perturbation: uniform infinity norm is 2, spectral radius 0.
    assert componentwise_radius(_matrix(((1, 0), (0, 1))),
                                _matrix(((0, 2), (0, 0))), (F(1), F(3))) == (F(6), F(0))


def test_all_perturbations_against_independent_two_by_two_oracle():
    inv = _matrix(((F(2, 3), F(-1, 3)), (F(-1, 3), F(2, 3))))
    e = _matrix(((F(1, 8), F(1, 10)), (F(1, 9), F(1, 7))))
    nominal = (F(2), F(-1))
    radius = componentwise_radius(inv, e, nominal)
    # A=[[2,1],[1,2]], b=(3,0); enumerate interior and box corners.
    for signs in product((-1, 0, 1), repeat=4):
        a, b, c, d = (v+s*u for v, s, u in zip((2, 1, 1, 2), signs,
                                                e[0]+e[1], strict=True))
        det = a*d-b*c
        assert det != 0
        actual = (3*d/det, -3*c/det)
        assert all(abs(v-x) <= r for v, x, r in zip(actual, nominal, radius, strict=True))


@pytest.mark.parametrize('error', [F(1), F(2)])
def test_reject_singular_or_unstable_box(error):
    with pytest.raises(ValueError, match='Uncertifiable'):
        componentwise_radius(((F(1),),), ((error,),), (F(1),))


def test_zero_and_invalid_inputs():
    assert componentwise_radius(((F(1),),), ((F(0),),), (F(4),)) == (F(0),)
    for bad in (((F(-1),),), ((1,),), ((F(0), F(1)),)):
        with pytest.raises(ValueError):
            componentwise_radius(((F(1),),), bad, (F(4),))
