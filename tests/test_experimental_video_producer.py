import pytest

from sanvic.experimental_video_producer import DemoObservation, evaluate_synthetic_demo
from sanvic.temporal import Interval, ObservationRef, SessionClock


CLOCK = SessionClock('synthetic-source', 'synthetic-session', 'synthetic', 'generated', 40)
LEFT, TOUCH, RIGHT = (-.5, -.2), (-.1, .1), (.2, .5)


def sample(i, bounds, *, time=None, continuous=True, contact=True, status='observation'):
    return DemoObservation(ObservationRef(CLOCK.session_id, i*40 if time is None else time, i),
                           bounds, continuous, contact, status)


def run(rows, **kwargs):
    options = dict(expected_observations=3, margin=.08, max_gap_ns=80,
                   max_crossing_ns=200, close_reason='source_closed') | kwargs
    return evaluate_synthetic_demo(CLOCK, rows, **options)


def positive():
    return [sample(0, LEFT), sample(1, TOUCH), sample(2, RIGHT)]


def test_a_single_event_with_original_bracket():
    result = run(iter(positive()))
    assert result.complete and result.reason == 'one_candidate'
    assert result.event is not None
    assert result.event.interval == Interval(0, 80)
    assert result.event.evidence_frame_indexes == (0, 1, 2)
    assert result.geometry_coverage == (Interval(0, 80),)
    assert len(result.trace) == 3


def test_b_same_side():
    result = run([sample(i, LEFT) for i in range(3)])
    assert result.complete and result.event is None and result.reason == 'no_candidate'


@pytest.mark.parametrize('middle', [sample(1, TOUCH, contact=False),
                                  sample(1, TOUCH, continuous=False),
                                  sample(1, None, continuous=False, contact=False, status='abstain'),
                                  sample(1, None, continuous=False, contact=False, status='skipped'),
                                  sample(1, TOUCH, time=0)])
def test_c_unknown_contact_gap_or_tie(middle):
    result = run([sample(0, LEFT), middle, sample(2, RIGHT)])
    assert result.complete and result.event is None
    assert result.reason == 'interrupted_geometry'
    assert result.geometry_coverage == ()
    assert len(result.trace) == 3


def test_c_gap_boundary_and_index_gap():
    assert run([sample(0, LEFT), sample(1, TOUCH, time=80),
                sample(2, RIGHT, time=160)]).event is not None
    assert run([sample(0, LEFT), sample(1, TOUCH, time=81),
                sample(2, RIGHT, time=160)]).event is None
    assert run([sample(0, LEFT), sample(2, TOUCH), sample(3, RIGHT)]).event is None


@pytest.mark.parametrize('reason', ['cancelled', 'read_failed', 'reset', 'eof_or_decode_failure'])
def test_no_projection_after_unclean_close(reason):
    result = run(positive(), close_reason=reason)
    assert not result.complete and result.event is None
    assert result.reason == reason
    assert result.trace[-1].decision.kind == 'event'  # audit, not eligible output


def test_count_mismatch_and_overflow():
    assert run(positive()[:2]).reason == 'source_count_mismatch'
    result = run(positive()+[sample(3, RIGHT)])
    assert result.reason == 'source_count_exceeded' and result.event is None
    assert len(result.trace) == 3
    with pytest.raises(ValueError):
        run([], expected_observations=257)


def test_iterator_failure_after_candidate():
    def source():
        yield from positive()
        raise OSError('private failure details')
    result = run(source())
    assert not result.complete and result.event is None
    assert result.reason == 'source_iteration_failed'


def test_multiple_crossings_are_not_projectable():
    result = run(positive()+[sample(3, TOUCH), sample(4, LEFT)], expected_observations=5)
    assert result.complete and result.event is None and result.reason == 'multiple_candidates'


def test_non_synthetic_clock_rejected():
    clock = SessionClock('video-source', 'video-session', 'video_position', 'reported', 40)
    with pytest.raises(ValueError, match='synthetic demo profile'):
        evaluate_synthetic_demo(clock, [], expected_observations=1, margin=.08,
                                max_gap_ns=80, max_crossing_ns=200, close_reason='source_closed')


def test_reset_required_on_timestamp_regression():
    result = run([sample(0, LEFT), sample(1, TOUCH), sample(2, RIGHT, time=39)])
    assert result.reason == 'session_reset_required' and result.event is None
    assert not result.complete


def test_nonobservation_cannot_supply_geometry():
    with pytest.raises(ValueError, match='cannot attest'):
        run([sample(0, LEFT), sample(1, TOUCH, status='skipped'), sample(2, RIGHT)])
