import pytest
from dataclasses import replace

from sanvic.action_producer import ActionCandidate, ActionProducer
from sanvic.offline_action_sequence import LiftPlaceComposer
from sanvic.offline_action_time import ActionTimeSettings
from sanvic.temporal import Interval, ObservationRef

BASE = 2**53 + 1


def actions(labels, *, gap=0, cut=False):
    producer = ActionProducer(ActionTimeSettings(2, .6, .2, 10, 2, 30), BASE + 10_000)
    results = []
    t = BASE
    index = 0
    previous = None
    for n, label in enumerate(labels):
        if cut and n == 1:
            producer.interrupt('cut')
            previous = None
        for scores in (((.9, .1) if label == 0 else (.1, .9)),
                       ((.9, .1) if label == 0 else (.1, .9)), None):
            ref = ObservationRef('clip', t, index)
            result = producer.update(ref, scores, previous_cell=Interval(previous, t) if previous is not None else None)
            if result is not None:
                assert isinstance(result, ActionCandidate)
                results.append(result)
            previous = t
            t += 10
            index += 1
        # Zero additional delay still has a 10 ns observed background gap.
        t += gap
    return results


def test_exact_order_and_bridge_from_real_producer():
    lift, place = actions((0, 1))
    engine = LiftPlaceComposer(10)
    assert engine.update(lift) is None
    result = engine.update(place, bridge=Interval(lift.interval.end_ns, place.interval.start_ns))
    assert result.lift is lift and result.place is place
    assert result.span == Interval(BASE, BASE + 50)


@pytest.mark.parametrize('case', ['uncovered', 'too_long', 'cut', 'interrupt'])
def test_no_sequence_through_invalid_continuity(case):
    lift, place = actions((0, 1), cut=case == 'cut')
    engine = LiftPlaceComposer(9 if case == 'too_long' else 10)
    engine.update(lift)
    if case == 'interrupt':
        engine.interrupt()
    bridge = Interval(lift.interval.end_ns, place.interval.start_ns) if case in ('too_long', 'interrupt') else None
    assert engine.update(place, bridge=bridge) is None


def test_consecutive_lift_replaces_not_skips_and_place_consumes():
    first, second, place, last = actions((0, 0, 1, 1))
    engine = LiftPlaceComposer(100)
    for candidate in (first, second):
        assert engine.update(candidate) is None
    pair = engine.update(place, bridge=Interval(second.interval.end_ns, place.interval.start_ns))
    assert pair.lift is second
    assert engine.update(last, bridge=Interval(place.interval.end_ns, last.interval.start_ns)) is None


def test_replay_clears_chain_and_keeps_watermark():
    lift, place = actions((0, 1))
    engine = LiftPlaceComposer(100)
    engine.update(lift)
    with pytest.raises(ValueError, match='nonmonotonic'):
        engine.update(lift)
    assert engine.update(place, bridge=Interval(lift.interval.end_ns, place.interval.start_ns)) is None


def test_reject_incorrect_bridge_and_cross_session():
    lift, place = actions((0, 1))
    engine = LiftPlaceComposer(100)
    engine.update(lift)
    with pytest.raises(ValueError, match='Bridge'):
        engine.update(place, bridge=Interval(lift.interval.end_ns + 1, place.interval.start_ns))
    action = place.run.action
    other = replace(place, run=replace(place.run, action=replace(action,
                    first=replace(action.first, session_id='other'),
                    confirmation=replace(action.confirmation, session_id='other')),
                    last=replace(place.run.last, session_id='other')))
    with pytest.raises(ValueError, match='Mixed'):
        engine.update(other)
    assert engine.update(place, bridge=Interval(lift.interval.end_ns, place.interval.start_ns)) is None


@pytest.mark.parametrize('gap', [True, -1, 1.0, 2**63])
def test_invalid_settings(gap):
    with pytest.raises(ValueError):
        LiftPlaceComposer(gap)


def test_adjacent_actions_require_no_fabricated_bridge():
    producer = ActionProducer(ActionTimeSettings(2, .6, .2, 10, 2, 30), BASE + 100)
    output = []
    for i, scores in enumerate(((.9, .1), (.9, .1), (.1, .9), (.1, .9), None)):
        t = BASE + i * 10
        candidate = producer.update(ObservationRef('clip', t, i), scores,
                                    previous_cell=Interval(t - 10, t) if i else None)
        if candidate is not None:
            output.append(candidate)
    lift, place = output
    engine = LiftPlaceComposer(0)
    assert engine.update(lift) is None
    pair = engine.update(place)
    assert pair.span == Interval(BASE, BASE + 40)
