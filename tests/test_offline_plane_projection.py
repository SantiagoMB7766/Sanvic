from fractions import Fraction

import pytest

from sanvic.offline_physical_decision import PhysicalObservation, evaluate_physical_evidence
from sanvic.offline_plane_projection import PlaneProjection, nominal_strip_coefficients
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


def _nominal_value(coeff, x, y):
    a, b, c, d, e, f = coeff
    return (a*x+b*y+c)/(d*x+e*y+f)


def test_nominal_affine_oblique():
    # Parallel transverse lines need not be perpendicular to the strip.
    p = nominal_strip_coefficients(((10, 10), (50, 20), (50, 90), (10, 80)),
                                   160, (0, 0, 100, 100))
    assert _nominal_value(p, 30, 40) == pytest.approx(0, abs=1e-12)
    assert _nominal_value(p, 10, 75) == pytest.approx(-80)
    assert _nominal_value(p, 50, 5) == pytest.approx(80)


def test_nominal_perspective():
    corners = ((10, 20), (110, 20), (88, 96), (8, 96))
    p = nominal_strip_coefficients(corners, 160, (0, 0, 120, 110))
    for i in range(11):
        for j in range(11):
            u, v = i/10, j/10
            x, y = (10+100*u)/(1+.25*v), (20+100*v)/(1+.25*v)
            assert _nominal_value(p, x, y) == pytest.approx(160*u-80, abs=1e-10)
    # Synthetic error budget includes coefficient rounding; not real calibration.
    lo, hi = PlaneProjection(p, (0, 0, 120, 110), 1+1e-10).project_interval((60, 20, 60, 20))
    assert lo <= -1 and hi >= 1


@pytest.mark.parametrize('corners', [
    ((10, 20), (110, 20), (8, 96), (88, 96)),
    ((10, 20), (10, 20), (88, 96), (8, 96)),
    ((10, 20), (110, 20), (50, 21), (8, 96)),
    ((10, 20), (110, 20), (88, 96), (8, 200)),
])
def test_bad_quad(corners):
    with pytest.raises(ValueError):
        nominal_strip_coefficients(corners, 160, (0, 0, 120, 110))


@pytest.mark.parametrize('width', [0, -1, .5, True, float('inf')])
def test_bad_width(width):
    with pytest.raises(ValueError):
        nominal_strip_coefficients(((10, 20), (110, 20), (88, 96), (8, 96)),
                                   width, (0, 0, 120, 110))


def test_pole_in_extended_domain():
    with pytest.raises(ValueError, match='pole'):
        nominal_strip_coefficients(((10, 20), (110, 20), (88, 96), (8, 96)),
                                   160, (0, 0, 120, 500))

def test_resized_projection_identity():
    p = PlaneProjection((2, -3, 10, .125, .25, 1), DOMAIN, .1)
    rect = (7, 9, 41, 79)
    assert p.project_resized_interval(rect, native_size=(101, 101),
                                      resized_size=(101, 101)) == p.project_interval(rect)


@pytest.mark.parametrize('native,resized', [
    ((101, 101), (37, 59)),
    ((2160, 1330), (1200, 739)),
    ((2160, 1276), (1200, 709)),
    ((2160, 1338), (1200, 743)),
    ((9, 7), (1, 1)),
])
def test_resized_projection_exact_oracle(native, resized):
    nw, nh = native
    rw, rh = resized
    p = PlaneProjection((2, -3, 10, .125, .25, 1), (0, 0, nw-1, nh-1), .1)
    for region in ((0, 0, 0, 0), (rw-1, rh-1, rw-1, rh-1), (0, 0, rw-1, rh-1)):
        lo, hi = p.project_resized_interval(region, native_size=native, resized_size=resized)
        for u in (region[0], region[2]):
            for v in (region[1], region[3]):
                x = Fraction((2*u+1)*nw-rw, 2*rw)
                y = Fraction((2*v+1)*nh-rh, 2*rh)
                val = (2*x-3*y+10)/(x/8+y/4+1)
                assert Fraction(lo) <= val-Fraction(.1)
                assert val+Fraction(.1) <= Fraction(hi)


def test_resized_projection_does_not_extrapolate_or_clip():
    p = PlaneProjection(AFFINE, (10, 10, 90, 90), 0)
    assert p.project_resized_interval((0, 0, 1, 1), native_size=(101, 101),
                                      resized_size=(51, 51)) is None
    assert p.project_resized_interval((50, 0, 51, 1), native_size=(101, 101),
                                      resized_size=(51, 51)) is None


@pytest.mark.parametrize('native,resized', [
    ((0, 100), (1, 1)), ((True, 100), (1, 1)), ((100, 100), (101, 50)),
    ((100, 100), (50, 0)), ((100, 100), (50., 50)), ([100, 100], (50, 50)),
])
def test_resized_projection_rejects_bad_grid(native, resized):
    with pytest.raises(ValueError):
        PlaneProjection(AFFINE, DOMAIN, 0).project_resized_interval(
            (0, 0, 0, 0), native_size=native, resized_size=resized,
        )


def test_resized_footprint_identity_and_uncertainty():
    p = PlaneProjection(AFFINE, DOMAIN, 2)
    grid = dict(native_size=(101, 101), resized_size=(101, 101))
    lo, hi = (47, 0, 49, 0), (60, 0, 62, 0)
    assert p.footprint_from_resized_extrema(lo, hi, **grid) == p.footprint_from_extrema(lo, hi)
    assert p.footprint_from_resized_extrema(lo, hi, **grid).conservative_bounds(100) is None
    assert p.footprint_from_resized_extrema((48, 0, 51, 0), (52, 0, 53, 0), **grid) is None


@pytest.mark.parametrize('native,resized', [((2160, 1330), (1200, 739)),
                                         ((2160, 1276), (1200, 709)),
                                         ((2160, 1338), (1200, 743))])
def test_resized_footprint_exact_oracle(native, resized):
    p = PlaneProjection((1, 0, -1000, 0, 0, 1),
                        (0, 0, native[0]-1, native[1]-1), .1)
    lo, hi = (200, 100, 203, 103), (240, 100, 243, 103)
    f = p.footprint_from_resized_extrema(lo, hi, native_size=native, resized_size=resized)
    assert f is not None
    for rect, bounds in ((lo, (f.lo_min, f.lo_max)), (hi, (f.hi_min, f.hi_max))):
        for x in range(rect[0], rect[2]+1):
            value = (Fraction(x)+Fraction(1, 2))*native[0]/resized[0]-Fraction(1, 2)-1000
            assert Fraction(bounds[0]) <= value-Fraction(.1)
            assert Fraction(bounds[1]) >= value+Fraction(.1)


def test_resized_footprint_rejects_domain_and_bad_grid():
    p = PlaneProjection(AFFINE, (10, 10, 90, 90), 0)
    grid = dict(native_size=(101, 101), resized_size=(51, 51))
    assert p.footprint_from_resized_extrema((0, 0, 1, 1), (20, 20, 21, 21), **grid) is None
    assert p.footprint_from_resized_extrema((10, 10, 11, 11), (50, 20, 51, 21), **grid) is None
    with pytest.raises(ValueError):
        p.footprint_from_resized_extrema((0, 0, 0, 0), (1, 0, 1, 0),
                                         native_size=(101, 101), resized_size=(102, 51))


@pytest.mark.parametrize('reverse', [False, True])
def test_resized_footprint_physical_decision(reverse):
    p = PlaneProjection(AFFINE, DOMAIN, 1)
    extrema = [(35, 44), (20, 30), (5, 14)]
    if reverse:
        extrema.reverse()
    clock = SessionClock('lab', 'session', 'video_position', 'reported', 40)
    rows = (PhysicalObservation(
        ObservationRef('session', 40*i, i),
        p.footprint_from_resized_extrema((lo, 10, lo, 10), (hi, 10, hi, 10),
                                         native_size=(101, 101), resized_size=(51, 51)),
        True, True, True,
    ) for i, (lo, hi) in enumerate(extrema))
    result = evaluate_physical_evidence(clock, rows, expected_ns=(0, 40, 80),
                                        scale_mm=100, calibration_id='generated', margin=.08,
                                        max_gap_ns=80, max_crossing_ns=200,
                                        close_reason='source_closed')
    assert result.candidate is not None
    assert result.candidate.direction == (1 if reverse else -1)
    assert result.verified_coverage[0].duration_ns == 80



def test_contact_witnesses_bound_physical_extrema_without_assuming_extrema():
    p = PlaneProjection(AFFINE, DOMAIN, 0)
    # Only points of the support are known, not which are the extrema.
    f = p.footprint_from_contact_witnesses(((40, 20, 42, 22), (56, 20, 58, 22)), 20)
    assert (f.lo_min, f.lo_max, f.hi_min, f.hi_max) == (-14, -8, 6, 12)
    assert f.conservative_bounds(50)[0] < 0 < f.conservative_bounds(50)[1]
    # One uncertain point near the boundary is not confirmed contact.
    f = p.footprint_from_contact_witnesses(((49, 20, 51, 22),), 20)
    assert f.conservative_bounds(50) is None


def test_contact_witnesses_reject_impossible_and_extrapolated():
    p = PlaneProjection(AFFINE, DOMAIN, 0)
    assert p.footprint_from_contact_witnesses(((10, 0, 10, 0), (40, 0, 40, 0)), 20) is None
    assert p.footprint_from_contact_witnesses(((100, 0, 101, 0),), 20) is None
    for bad in (0, -1, True, float('nan'), float('inf')):
        with pytest.raises(ValueError):
            p.footprint_from_contact_witnesses(((10, 0, 10, 0),), bad)
    with pytest.raises(ValueError):
        p.footprint_from_contact_witnesses((), 20)


def test_contact_witnesses_contain_analytic_discs():
    p = PlaneProjection(AFFINE, DOMAIN, .25)
    for center in range(20, 81, 5):
        for radius in (2, 5, 10):
            for a in range(-radius, radius+1):
                for b in (-radius, 0, radius):
                    witnesses = tuple((center+v-.125, 10, center+v+.125, 10) for v in (a, b))
                    f = p.footprint_from_contact_witnesses(witnesses, 2*radius)
                    low, high = center-50-radius, center-50+radius
                    assert f.lo_min <= low <= f.lo_max
                    assert f.hi_min <= high <= f.hi_max


def test_outer_enclosure_without_witness_only_certifies_separated_side():
    p = PlaneProjection(AFFINE, DOMAIN, 0)
    f = p.footprint_from_outer_region((10, 10, 30, 30), ())
    assert (f.lo_min, f.lo_max, f.hi_min, f.hi_max) == (-40, -20, -40, -20)
    assert f.conservative_bounds(50)[1] < 0
    assert p.footprint_from_outer_region((40, 10, 60, 30), ()) is None
    assert p.footprint_from_outer_region((50, 10, 50, 30), ()) is None
    assert p.footprint_from_outer_region((90, 10, 101, 30), ()) is None


def test_outer_enclosure_fuses_contact_without_diameter():
    p = PlaneProjection(AFFINE, DOMAIN, 0)
    outer = (35, 10, 65, 30)
    witnesses = ((33, 15, 42, 20), (56, 20, 70, 25))
    f = p.footprint_from_outer_region(outer, witnesses)
    assert (f.lo_min, f.lo_max, f.hi_min, f.hi_max) == (-15, -8, 6, 15)
    assert f.conservative_bounds(50)[0] < 0 < f.conservative_bounds(50)[1]
    d = p.footprint_from_outer_region(outer, witnesses, diameter_upper_mm=20)
    assert (d.lo_min, d.lo_max, d.hi_min, d.hi_max) == (-14, -8, 6, 12)
    assert p.footprint_from_outer_region(outer, witnesses, diameter_upper_mm=13) is None
    assert p.footprint_from_outer_region(outer, ((40, 31, 45, 32),)) is None
    assert p.footprint_from_outer_region(outer, ((40, 10, 101, 20),)) is None
    uncertain = p.footprint_from_outer_region(outer, ((49, 10, 51, 15),))
    assert uncertain.conservative_bounds(50) is None


def test_outer_enclosure_contains_analytic_discs_with_and_without_diameter():
    p = PlaneProjection(AFFINE, DOMAIN, .25)
    for center in range(20, 81, 5):
        for radius in (2, 5, 10):
            outer = (center-radius-1, 0, center+radius+1, 30)
            for x in range(center-radius, center+radius+1):
                witnesses = ((x-.125, 10, x+.125, 10),)
                for diameter in (None, 2*radius):
                    f = p.footprint_from_outer_region(
                        outer, witnesses, diameter_upper_mm=diameter,
                    )
                    assert f.lo_min <= center-radius-50 <= f.lo_max
                    assert f.hi_min <= center+radius-50 <= f.hi_max


@pytest.mark.parametrize('bad', (0, -1, True, float('nan'), float('inf')))
def test_outer_enclosure_invalid_diameter(bad):
    p = PlaneProjection(AFFINE, DOMAIN, 0)
    with pytest.raises(ValueError):
        p.footprint_from_outer_region((10, 10, 20, 20), (), diameter_upper_mm=bad)
