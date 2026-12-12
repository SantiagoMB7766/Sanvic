"""Generated masks and independent exact geometry. No scene or media."""

from dataclasses import replace
from fractions import Fraction as F
from itertools import product
import random

import numpy as np
import pytest

from sanvic.offline_contact_provider import ContactPrediction, ContactProvider, _regions
from sanvic.offline_physical_pipeline import evaluate_physical_pipeline
from sanvic.offline_plane_projection import PlaneProjection
from sanvic.offline_strip_calibration import calibrate_strip
from sanvic.temporal import ObservationRef, SessionClock

DOMAIN = (0, 0, 99, 59)
PROJECTION = PlaneProjection((1, 0, -50, 0, 0, 1), DOMAIN, .25)
FRAME = np.zeros((60, 100, 3), np.uint8)
FRAME.flags.writeable = False


def mask(x=50):
    m = np.zeros(FRAME.shape[:2], np.uint8)
    m[19:40, x-6:x+7] = 255
    return m


def provider(predict, **options):
    return ContactProvider('s', PROJECTION, predict, **(
        dict(radius_px=1, max_speed_px_s=500, max_gap_ns=80_000_000) | options))


def prediction(x=50):
    return ContactPrediction(mask(x), True, True, True)


def ref(i, t=None):
    return ObservationRef('s', i*40_000_000 if t is None else t, i)


def inside(box, point):
    x, y = point
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


@pytest.mark.parametrize('seed', range(32))
def test_exhaustive_witness_sets(seed):
    rng = random.Random(seed)
    m = np.zeros((26, 28), np.uint8)
    x, y = 12, 12
    for _ in range(25):
        m[y, x] = 1
        x = max(6, min(20, x+rng.choice((-1, 0, 1))))
        y = max(6, min(19, y+rng.choice((-1, 0, 1))))
    a, b, c = [rng.randint(-7, 7) for _ in range(3)]
    d, e = rng.randint(-2, 2)/128, rng.randint(-2, 2)/128
    p = PlaneProjection((a, b, c, d, e, 2), (0, 0, 27, 25), seed % 4 / 8)
    error = F(p.error_mm)
    for r in range(3):
        lower, upper, _ = _regions(m, p, r)
        # Enumerate every pixel's entire uncertainty square on a half-pixel
        # grid, independently of the hull and clipping implementation.
        bounds = []
        for j, i in zip(*np.nonzero(m), strict=True):
            values = []
            for dx, dy in product(range(-2*r, 2*r+1), repeat=2):
                u, v = int(i)+F(dx, 2), int(j)+F(dy, 2)
                z = (a*u+b*v+c)/(F(d)*u+F(e)*v+2)
                values.append((z, (u, v)))
            bounds.append(values)
        lo_limit = min(max(z for z, _ in vals) for vals in bounds)+2*error
        hi_limit = max(min(z for z, _ in vals) for vals in bounds)-2*error
        for vals in bounds:
            for z, point in vals:
                if z <= lo_limit:
                    assert inside(lower, point)
                if z >= hi_limit:
                    assert inside(upper, point)


def test_ties_and_opposite_projection_errors_are_not_lost():
    left, right, _ = _regions(mask(), PROJECTION, 1)
    assert left == (43, 18, 45.5, 40)
    assert right == (54.5, 18, 57, 40)
    assert PROJECTION.footprint_from_extrema(left, right).conservative_bounds(50) is not None


def test_sensor_clipping_domain_and_ambiguity():
    clipped = mask(7)
    island = mask()
    island[21:38, 46:55] = 0
    island[25, 50] = 1
    for m in (clipped, island, mask(30) | mask(70), np.zeros_like(island)):
        assert _regions(m, PROJECTION, 1) is None
    small = PlaneProjection(PROJECTION.coefficients, (44, 19, 56, 39), .25)
    assert _regions(mask(), small, 1) is None


def test_degenerate_hull_and_uncertain_order_withhold():
    single = np.zeros_like(mask())
    single[20, 40] = 1
    low, high, _ = _regions(single, PROJECTION, 0)
    assert low == high == (40, 20, 40, 20)
    assert PROJECTION.footprint_from_extrema(low, high) is None
    huge = PlaneProjection(PROJECTION.coefficients, DOMAIN, 20)
    low, high, _ = _regions(mask(), huge, 1)
    assert huge.footprint_from_extrema(low, high) is None


@pytest.mark.parametrize('claim', ['support_verified', 'continuous', 'footprint_verified'])
def test_predictions_cannot_replace_external_claims(claim):
    obj = replace(prediction(), **{claim: False})
    track = provider(lambda r, f: obj if r.frame_index == 1 else prediction())
    assert track(ref(0), FRAME)
    assert track(ref(1), FRAME) is None
    assert track(ref(2), FRAME) is None
    with pytest.raises(ValueError):
        replace(obj, **{claim: 1})


def test_global_motion_infeasible_even_when_each_pair_can_fit():
    # Nominal x advances two pixels per step. Radius 1 at each end and
    # a one-pixel speed allowance permit any adjacent pair, but not four.
    track = provider(lambda r, f: prediction(40+2*r.frame_index), max_speed_px_s=25)
    assert all(track(ref(i), FRAME) for i in range(3))
    assert track(ref(3), FRAME) is None


def test_fractional_motion_never_rounded_up():
    track = provider(lambda r, f: prediction(40+3*r.frame_index), max_speed_px_s=25)
    assert track(ref(0), FRAME)
    assert track(ref(1, 39_999_999), FRAME) is None


@pytest.mark.parametrize('bad', [ref(2), ref(1, 0), ref(1, 80_000_001)])
def test_discontinuity_stops_before_predicting(bad):
    calls = []

    def pred(r, frame):
        calls.append(r)
        return prediction()

    track = provider(pred)
    assert track(ref(0), FRAME)
    assert track(bad, FRAME) is None and track(ref(3), FRAME) is None
    assert calls == [ref(0)]


@pytest.mark.parametrize('bad', [dict(radius_px=-1), dict(radius_px=33), dict(radius_px=True),
                                  dict(max_speed_px_s=-1), dict(max_gap_ns=0)])
def test_invalid_profile(bad):
    with pytest.raises(ValueError):
        provider(lambda r, f: None, **bad)


def test_invalid_inputs_and_callback_failure_cannot_resume():
    with pytest.raises(ValueError):
        provider(lambda r, f: prediction())(ref(0), FRAME.copy())
    with pytest.raises(ValueError):
        provider(lambda r, f: prediction())(ObservationRef('other', 0, 0), FRAME)
    for bad in (mask().astype(bool), mask()[:20], FRAME):
        with pytest.raises(ValueError):
            provider(lambda r, f: ContactPrediction(bad, True, True, True))(ref(0), FRAME)

    def fail(r, f):
        raise OSError()

    track = provider(fail)
    with pytest.raises(OSError):
        track(ref(0), FRAME)
    assert track(ref(1), FRAME) is None


@pytest.mark.parametrize('centres,direction', [
    ((30, 50, 70), 1), ((70, 50, 30), -1), ((30, 32, 34), None),
    ((30, 50, 70, 94), None), ((30, 54, 70), 1), ((30, 55, 70), None),
])
def test_pipeline_from_borrowed_pixels(centres, direction):
    fit = calibrate_strip(((10, 5), (90, 5), (90, 55), (10, 55)),
                          ((1/1024, 1/1024),)*4, 80, 1/1024, DOMAIN, other_error_mm=.25)
    projection = PlaneProjection(fit.coefficients, fit.domain, fit.error_mm)

    def predict(ref, image):
        assert not image.flags.writeable
        # Generated binary plane only. No color-based physical attestation.
        return ContactPrediction(image[:, :, 0], True, True, True)

    times = tuple(i*40_000_000 for i in range(len(centres)))
    frames = ((t, np.repeat(mask(x)[:, :, None], 3, axis=2))
              for t, x in zip(times, centres, strict=True))
    track = ContactProvider('s', projection, predict, radius_px=1, max_speed_px_s=600,
                            max_gap_ns=80_000_000)
    out = evaluate_physical_pipeline(
        SessionClock('lab', 's', 'video_position', 'reported', 40_000_000), frames,
        expected_ns=times, frame_shape=FRAME.shape, projection=projection,
        calibration_verified=True, calibration_id='generated', provider=track, scale_mm=50,
        geometry=dict(hue=(100, 130), saturation_min=80, value_min=40, min_area=30,
                      max_area=500, boundary_x=50, scale_px=100, padding_px=1),
        margin=.08, max_gap_ns=80_000_000, max_crossing_ns=200_000_000,
        max_step_px=32, min_area_ratio=.75, close_reason='source_closed')
    assert out.physical.complete
    if direction is None:
        assert out.physical.candidate is None
    else:
        assert out.physical.candidate.direction == direction
