from fractions import Fraction

import pytest

from sanvic.offline_physical_decision import PhysicalObservation, evaluate_physical_evidence
from sanvic.offline_plane_projection import PlaneProjection
from sanvic.temporal import ObservationRef, SessionClock


DOMAIN = (0, 0, 100, 100)
AFFINE = (1, 0, -50, 0, 0, 1)


def test_affine_and_error():
    p = PlaneProjection(AFFINE, DOMAIN, 2)
    assert p.project_interval((20, 10, 30, 40)) == (-32, -18)
    assert p.project_interval((50, 50, 50, 50)) == (-2, 2)
    assert p.project_interval((0, 0, 100, 100)) == (-52, 52)


def test_perspective_corners_and_interior_containment():
    p = PlaneProjection((2, -3, 10, .125, .25, 1), DOMAIN, .1)
    lo, hi = p.project_interval((7, 9, 41, 79))
    for x in range(7, 42):
        for y in range(9, 80):
            value = Fraction(2*x-3*y+10)/(Fraction(x, 8)+Fraction(y, 4)+1)
            assert Fraction(lo) <= value-Fraction(.1)
            assert value+Fraction(.1) <= Fraction(hi)
    assert lo < hi


def test_outward_rounding_of_thirds():
    p = PlaneProjection((1, 0, 0, 0, 0, 3), DOMAIN, 0)
    lo, hi = p.project_interval((1, 0, 1, 0))
    assert Fraction(lo) <= Fraction(1, 3) <= Fraction(hi)
    assert lo < hi


def test_subnormal_never_certifies_side():
    p = PlaneProjection((0, 0, 5e-324, 0, 0, 1e308), DOMAIN, 0)
    lo, hi = p.project_interval((1, 0, 1, 0))
    assert lo == 0 and hi > 0


def test_nonrepresentable_output_abstains():
    p = PlaneProjection((0, 0, 1e308, 0, 0, 5e-324), DOMAIN, 0)
    assert p.project_interval((1, 1, 1, 1)) is None


@pytest.mark.parametrize('region', [(0, 0, 101, 100), (99, 99, 100, 101)])
def test_no_extrapolation(region):
    assert PlaneProjection(AFFINE, DOMAIN, 0).project_interval(region) is None


@pytest.mark.parametrize('coeff', [(1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, -50),
                                    (1, 0, 0, 0, 0, -1), (1, 0, 0, 0, 0, 0)])
def test_denominator_pole(coeff):
    with pytest.raises(ValueError):
        PlaneProjection(coeff, DOMAIN, 0)


@pytest.mark.parametrize('coeff,domain,error', [
    ((True, 0, 0, 0, 0, 1), DOMAIN, 0),
    ((float('nan'), 0, 0, 0, 0, 1), DOMAIN, 0),
    ((10**400, 0, 0, 0, 0, 1), DOMAIN, 0),
    (AFFINE, (0, 0, 0, 100), 0),
    (AFFINE, (1, 0, 0, 100), 0),
    (AFFINE, DOMAIN, -1),
    (AFFINE, DOMAIN, float('inf')),
])
def test_invalid_calibration(coeff, domain, error):
    with pytest.raises(ValueError):
        PlaneProjection(coeff, domain, error)


def test_uncertain_extrema_order_and_contact():
    p = PlaneProjection(AFFINE, DOMAIN, 2)
    assert p.footprint_from_extrema((48, 0, 51, 0), (52, 0, 53, 0)) is None
    assert p.footprint_from_extrema((101, 0, 102, 0), (99, 0, 100, 0)) is None
    footprint = p.footprint_from_extrema((47, 0, 49, 0), (60, 0, 62, 0))
    assert footprint.conservative_bounds(100) is None


@pytest.mark.parametrize('reverse', [False, True])
def test_integration_with_physical_decision(reverse):
    p = PlaneProjection(AFFINE, DOMAIN, 1)
    extrema = [(70, 90), (40, 60), (10, 30)]
    if reverse:
        extrema.reverse()
    clock = SessionClock('lab', 'session', 'video_position', 'reported', 40)
    rows = (PhysicalObservation(ObservationRef('session', 40*i, i),
                                p.footprint_from_extrema((l, 10, l, 10), (h, 10, h, 10)),
                                True, True, True)
            for i, (l, h) in enumerate(extrema))
    r = evaluate_physical_evidence(clock, rows, expected_ns=(0, 40, 80), scale_mm=100,
                                   calibration_id='generated', margin=.08, max_gap_ns=80,
                                   max_crossing_ns=200, close_reason='source_closed')
    assert r.candidate.direction == (1 if reverse else -1)
    assert r.verified_coverage[0].duration_ns == 80
