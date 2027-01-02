"""Independent forward projection and exhaustive discrete uncertainty boxes."""
from dataclasses import replace
from fractions import Fraction
from itertools import product
from math import ceil, floor

import pytest

from tools.contact_gap import Vertical, gap_bounds


@pytest.mark.parametrize("pole", [-100, 200])
def test_forward_projection_inverted_with_outward_rounding(pole):
    # Generate y(z) = (100 + pole*k*z)/(1+k*z). The implementation
    # receives image measurements only, never the coefficient k.
    k = Fraction(1, 200000 if pole < 0 else -400000)

    def image(z):
        y = 1000*(100 + pole*k*z)/(1+k*z)
        return floor(y), ceil(y)

    calibration = Vertical(image(0), image(80000), (1000*pole,)*2, (80000,)*2)
    for z in range(-500, 90001, 137):
        lo, hi = gap_bounds(calibration, image(z), 500)
        assert lo <= z-500 <= z <= hi
        # Invert the generating camera for both possible marker ordinates.
        exact = []
        for m, y in product(calibration.marker, image(z)):
            slope = Fraction(m-100000, 80000*(1000*pole-m))
            exact.append(Fraction(y-100000, 1000*pole-y)/slope)
        assert lo == floor(min(exact))-500
        assert hi == ceil(max(exact))


@pytest.mark.parametrize("pole", [(-4, -2), (25, 27)])
@pytest.mark.parametrize("point", [(7, 9), (12, 14), (19, 21), (21, 23)])
def test_extrema_match_all_integer_combinations(pole, point):
    v = Vertical((19, 21), (9, 11), pole, (35, 37))
    values = []
    for t, m, p, y, h in product(*(range(a, b+1) for a, b in
                                    (v.table, v.marker, pole, point, v.height_um))):
        # Solve the inverse linear system with the vanishing point as asymptote.
        slope = Fraction(m-t, h*(p-m))
        values.append(Fraction(y-t, p-y)/slope)
    assert gap_bounds(v, point, 3) == (floor(min(values))-3, ceil(max(values)))


def test_pole_and_missing_lower_edge_do_not_prove_contact():
    v = Vertical((20, 20), (10, 10), (-5, -5), (100, 100))
    assert gap_bounds(v, (20, 20), 0) == (0, 0)
    assert gap_bounds(v, (20, 20), None) is None
    assert gap_bounds(v, (-5, 0), 0) is None
    assert gap_bounds(replace(v, vanishing=(15, 16)), (17, 18), 0) is None
    for bad in (True, -1, 1.0, 2**53):
        with pytest.raises(ValueError):
            gap_bounds(v, (18, 19), bad)
    for bad in ((0, True), (10, 9), (5.0, 8), (1,), [1, 2]):
        with pytest.raises(ValueError):
            gap_bounds(v, bad, 0)
    with pytest.raises(ValueError):
        replace(v, marker=(10, 20))
