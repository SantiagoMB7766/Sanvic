import pytest

from sanvic.offline_physical_decision import (
    FootprintEnvelope, PhysicalObservation, evaluate_physical_evidence,
)
from sanvic.temporal import ObservationRef, SessionClock


CLOCK = SessionClock('lab', 'session', 'video_position', 'reported', 40)
POS = FootprintEnvelope(20, 22, 38, 40)
TOUCH = FootprintEnvelope(-12, -10, 10, 12)
NEG = FootprintEnvelope(-40, -38, -22, -20)
AMBIGUOUS = FootprintEnvelope(-2, 1, 10, 12)
PROFILE = dict(scale_mm=100, calibration_id='calibration', margin=.08,
               max_gap_ns=80, max_crossing_ns=200, close_reason='source_closed')


def observations(footprints, *, schedule=None, bad_index=None, bad_field=None):
    times = tuple(range(0, 40*len(footprints), 40)) if schedule is None else schedule
    for i, (t, bounds) in enumerate(zip(times, footprints)):
        flags = dict(support_verified=True, continuous=True, footprint_verified=True)
        if i == bad_index:
            flags[bad_field] = False
        yield PhysicalObservation(ObservationRef('session', t, i), bounds, **flags)


def run(footprints, *, schedule=None, bad_index=None, bad_field=None, **changes):
    times = tuple(range(0, 40*len(footprints), 40)) if schedule is None else schedule
    return evaluate_physical_evidence(
        CLOCK, observations(footprints, schedule=times, bad_index=bad_index, bad_field=bad_field),
        expected_ns=times, **(PROFILE | changes),
    )


@pytest.mark.parametrize('points,direction', [((POS, TOUCH, NEG), -1), ((NEG, TOUCH, POS), 1)])
def test_verified_crossing(points, direction):
    r = run(points)
    assert r.complete and r.reason == 'physical_candidate_offline'
    assert r.candidate.direction == direction
    assert r.candidate.evidence_frame_indexes == (0, 1, 2)
    assert r.candidate.interval.duration_ns == 80
    assert r.abstentions == 0 and r.verified_coverage[0].duration_ns == 80
    assert not hasattr(r, 'event')


def test_possible_contact_is_not_contact():
    assert AMBIGUOUS.conservative_bounds(100) is None
    r = run((POS, AMBIGUOUS, NEG))
    assert r.candidate is None and r.reason == 'evidence_incomplete'
    assert r.abstentions and not r.verified_coverage


def test_outer_bounds_for_side_and_inner_for_contact():
    assert POS.conservative_bounds(100) == pytest.approx((.2, .4))
    assert TOUCH.conservative_bounds(100) == pytest.approx((-.1, .1))
    assert FootprintEnvelope(1, 2, 2, 3).conservative_bounds(100) == pytest.approx((.01, .03))
    assert FootprintEnvelope(-2, 1, -1, 2).conservative_bounds(100) is None


@pytest.mark.parametrize('field', ['support_verified', 'continuous', 'footprint_verified'])
@pytest.mark.parametrize('index', [0, 1, 3])
def test_loss_before_or_after_crossing(field, index):
    r = run((POS, TOUCH, NEG, NEG), bad_index=index, bad_field=field)
    assert r.candidate is None and r.reason == 'evidence_incomplete'


def test_missing_calibration_and_footprint():
    r = run((POS, TOUCH, NEG), scale_mm=None, calibration_id=None)
    assert r.complete and r.reason == 'calibration_missing' and r.abstentions == 3
    assert r.candidate is None and not r.verified_coverage
    assert run((POS, None, NEG)).candidate is None


def test_gap_and_window():
    assert run((POS, TOUCH, NEG), schedule=(0, 81, 121)).candidate is None
    assert run((POS, TOUCH, NEG), max_crossing_ns=79).candidate is None


def test_negative_multiple_and_cancelled():
    assert run((POS, POS, POS)).reason == 'no_candidate'
    assert run((POS, TOUCH, NEG, TOUCH, POS)).reason == 'multiple_candidates'
    assert run((POS, TOUCH, NEG), close_reason='cancelled').candidate is None


def test_bad_schedule_source_and_cleanup():
    r = evaluate_physical_evidence(CLOCK, observations((POS, TOUCH)),
                                   expected_ns=(0, 40, 80), **PROFILE)
    assert not r.complete and r.reason == 'count_mismatch'
    closed = []

    def source():
        try:
            yield next(observations((POS,)))
            raise RuntimeError('read failed')
        finally:
            closed.append(True)

    r = evaluate_physical_evidence(CLOCK, source(), expected_ns=(0, 40), **PROFILE)
    assert r.reason == 'source_failed' and closed == [True]
    r = evaluate_physical_evidence(CLOCK, observations((POS, TOUCH)),
                                   expected_ns=(0,), **PROFILE)
    assert not r.complete and r.reason == 'extra_observation'
    r = evaluate_physical_evidence(CLOCK, observations((POS, TOUCH), schedule=(0, 41)),
                                   expected_ns=(0, 40), **PROFILE)
    assert r.reason == 'observation_mismatch'


@pytest.mark.parametrize('changes', [dict(scale_mm=None), dict(scale_mm=0),
                                     dict(scale_mm=float('nan')), dict(calibration_id='bad id'),
                                     dict(close_reason='unknown')])
def test_invalid_profile(changes):
    with pytest.raises(ValueError):
        run((POS, TOUCH, NEG), **changes)


@pytest.mark.parametrize('values', [(1, 0, 1, 2), (0, 1, 3, 2),
                                    (float('nan'), 0, 1, 2), (False, 0, 1, 2)])
def test_invalid_envelope(values):
    with pytest.raises(ValueError):
        FootprintEnvelope(*values)


def test_outside_extent_and_wrong_clock():
    with pytest.raises(ValueError):
        run((POS, TOUCH, NEG), scale_mm=10)
    synthetic = SessionClock('lab', 'session', 'synthetic', 'generated', 40)
    with pytest.raises(ValueError):
        evaluate_physical_evidence(synthetic, (), expected_ns=(0,), **PROFILE)


def test_normalization_never_manufactures_contact():
    tiny = FootprintEnvelope(5e-324, 5e-324, 1e-323, 1e-323)
    assert tiny.conservative_bounds(1e308) is None
    assert FootprintEnvelope(-1e-323, -1e-323, -5e-324, -5e-324).conservative_bounds(1e308) is None
    assert FootprintEnvelope(-1, 0, 0, 1).conservative_bounds(100) == (0., 0.)
    with pytest.raises(ValueError):
        POS.conservative_bounds(0)
    with pytest.raises(ValueError):
        FootprintEnvelope(0, 0, 10**400, 10**400)
