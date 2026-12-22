from asyncio import CancelledError

import pytest

from sanvic.offline_physical_decision import (
    FootprintEnvelope, PhysicalObservation, evaluate_physical_evidence,
    evaluate_physical_evidence_blocks_lab,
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


@pytest.mark.parametrize("cancel,fail_close", [(True, False), (False, True), (True, True)])
def test_close_failure_cannot_mask_cancellation_after_candidate(cancel, fail_close):
    cancelled = CancelledError("source cancelled")
    cleanup = OSError("close failed")
    rows = observations((POS, TOUCH, NEG))

    class Source:
        closed = 0

        def __iter__(self):
            return self

        def __next__(self):
            row = next(rows, None)
            if row is not None:
                return row
            if cancel:
                raise cancelled
            raise StopIteration

        def close(self):
            self.closed += 1
            if fail_close:
                raise cleanup

    source = Source()
    with pytest.raises(CancelledError if cancel else OSError) as exc:
        evaluate_physical_evidence(CLOCK, source, expected_ns=(0, 40, 80), **PROFILE)
    assert source.closed == 1
    assert exc.value is (cancelled if cancel else cleanup)
    if cancel and fail_close:
        assert exc.value.__cause__ is cleanup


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


@pytest.mark.parametrize('points', [(POS, TOUCH, NEG), (POS, POS, POS),
                                   (POS, AMBIGUOUS, NEG), (POS, TOUCH, NEG, TOUCH, POS)])
def test_lab_blocks_match_single_block(points):
    times = tuple(40*i for i in range(len(points)))
    expected = run(points)
    for cut in range(1, len(times)):
        actual = evaluate_physical_evidence_blocks_lab(
            CLOCK, observations(points), expected_blocks=(times[:cut], times[cut:]), **PROFILE,
        )
        assert actual == expected


def test_lab_crossing_across_seam_and_original_limit():
    points = (POS,)*255 + (TOUCH,) + (NEG,)*21
    times = tuple(40*i for i in range(len(points)))
    blocks = (times[:256], times[256:])
    result = evaluate_physical_evidence_blocks_lab(
        CLOCK, observations(points), expected_blocks=blocks, **PROFILE,
    )
    assert result.complete and result.observations == 277 and result.abstentions == 0
    assert result.candidate.evidence_frame_indexes == (254, 255, 256)
    assert result.verified_coverage[0].duration_ns == times[-1]
    with pytest.raises(ValueError):
        evaluate_physical_evidence(CLOCK, observations(points), expected_ns=times, **PROFILE)


def test_lab_late_abstention_and_bad_tail():
    points = (POS,)*255 + (TOUCH,) + (NEG,)*21
    times = tuple(40*i for i in range(len(points)))
    blocks = (times[:256], times[256:])
    r = evaluate_physical_evidence_blocks_lab(
        CLOCK, observations(points, bad_index=270, bad_field='continuous'),
        expected_blocks=blocks, **PROFILE,
    )
    assert r.complete and r.observations == 277 and r.abstentions == 1
    assert r.candidate is None and r.reason == 'evidence_incomplete'
    for actual, reason in ((points[:-1], 'count_mismatch'), (points + (NEG,), 'extra_observation')):
        r = evaluate_physical_evidence_blocks_lab(
            CLOCK, observations(actual), expected_blocks=blocks, **PROFILE,
        )
        assert not r.complete and r.candidate is None and r.reason == reason


def test_lab_failure_after_last_observation():
    def source():
        yield from observations((POS, TOUCH, NEG))
        raise RuntimeError('native decoder failed during close')

    r = evaluate_physical_evidence_blocks_lab(
        CLOCK, source(), expected_blocks=((0, 40), (80,)), **PROFILE,
    )
    assert not r.complete and r.candidate is None and r.reason == 'source_failed'


@pytest.mark.parametrize('blocks', [(), ((),), ((0, 40), (40, 80)),
                                  ((0, 40), (20, 80)), ((0,), (True,)),
                                  (tuple(range(257)),), ((0,),)*17, ([0],)])
def test_lab_rejects_bad_blocks_without_consuming_source(blocks):
    def source():
        raise AssertionError('must not consume invalid schedule')
        yield  # pragma: no cover

    with pytest.raises(ValueError):
        evaluate_physical_evidence_blocks_lab(CLOCK, source(), expected_blocks=blocks, **PROFILE)
