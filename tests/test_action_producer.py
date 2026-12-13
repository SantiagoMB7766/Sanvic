import pytest

from sanvic.action_producer import ActionAbstention, ActionCandidate, ActionProducer
from sanvic.offline_action_time import ActionTimeSettings
from sanvic.temporal import Interval, ObservationRef


BASE = 2**53 + 1


def producer():
    return ActionProducer(ActionTimeSettings(2, .6, .2, 100, 2, 150), BASE + 1000)


def feed(engine, frame, offset, scores, previous=None, session="clip"):
    cell = Interval(BASE + previous, BASE + offset) if previous is not None else None
    return engine.update(ObservationRef(session, BASE + offset, frame), scores, previous_cell=cell)


@pytest.mark.parametrize("scores,label", [((.9, .1), 0), ((.1, .9), 1)])
def test_verified_background_establishes_exclusive_edge(scores, label):
    engine = producer()
    assert feed(engine, 0, 0, scores) is None
    assert feed(engine, 1, 100, scores, 0) is None
    result = feed(engine, 2, 200, None, 100)
    assert isinstance(result, ActionCandidate)
    assert result.interval == Interval(BASE, BASE + 200)
    assert result.run.action.label == label
    assert result.run.last.timestamp_ns == result.run.action.confirmation.timestamp_ns == BASE + 100
    assert engine.finish() is None


@pytest.mark.parametrize("operation,reason", [
    (lambda e: feed(e, 2, 200, None), "uncovered"),
    (lambda e: feed(e, 2, 300, None, 100), "gap"),
    (lambda e: feed(e, 3, 200, None, 100), "frame_omitted"),
    (lambda e: feed(e, 2, 100, None), "timestamp_conflict"),
    (lambda e: feed(e, 2, 200, None, 100, session="other"), "session_mixed"),
    (lambda e: feed(e, 2, 200, (.9, .9), 100), "uncertain_scores"),
    (lambda e: feed(e, 2, 200, (.1, .1), 100), "uncertain_scores"),
    (lambda e: e.interrupt("cut"), "cut"),
    (lambda e: e.interrupt("truncated"), "truncated"),
    (lambda e: e.finish(), "stream_end"),
])
def test_confirmation_without_eligible_close_abstains(operation, reason):
    engine = producer()
    feed(engine, 0, 0, (.9, .1))
    feed(engine, 1, 100, (.9, .1), 0)
    result = operation(engine)
    assert isinstance(result, ActionAbstention)
    assert result.reason == reason
    assert result.run.last.timestamp_ns == BASE + 100
    assert engine.finish() is None


def test_change_closes_first_action_and_cut_separates_later_block():
    engine = producer()
    feed(engine, 0, 0, (.9, .1))
    feed(engine, 1, 100, (.9, .1), 0)
    first = feed(engine, 2, 200, (.1, .9), 100)
    assert isinstance(first, ActionCandidate)
    assert first.run.reason == "change"
    assert engine.interrupt("cut") is None
    feed(engine, 3, 300, (.1, .9))
    feed(engine, 4, 400, (.1, .9), 300)
    second = feed(engine, 5, 500, None, 400)
    assert isinstance(second, ActionCandidate)
    assert second.block_index == first.block_index + 1
    assert second.run.action.label == 1
    assert second.interval == Interval(BASE + 300, BASE + 500)


@pytest.mark.parametrize("scores", [(.9, .9), (.1, .1)])
def test_uncertain_observation_breaks_block_after_completed_action(scores):
    engine = producer()
    feed(engine, 0, 0, (.9, .1))
    feed(engine, 1, 100, (.9, .1), 0)
    first = feed(engine, 2, 200, None, 100)
    assert isinstance(first, ActionCandidate)

    assert feed(engine, 3, 250, scores, 200) is None
    assert feed(engine, 4, 300, (.1, .9), 250) is None
    assert feed(engine, 5, 400, (.1, .9), 300) is None
    next_action = feed(engine, 6, 500, None, 400)
    assert isinstance(next_action, ActionCandidate)
    assert next_action.block_index == first.block_index + 1
    assert next_action.interval == Interval(BASE + 300, BASE + 500)


@pytest.mark.parametrize("break_stream", [
    lambda e: feed(e, 3, 150, None),
    lambda e: e.interrupt("cut"),
    lambda e: e.interrupt("reset"),
    lambda e: feed(e, 3, 250, None, 200, session="other"),
])
def test_break_cannot_reopen_clip_pts_already_observed(break_stream):
    engine = producer()
    feed(engine, 0, 0, (.9, .1))
    feed(engine, 1, 100, (.9, .1), 0)
    first = feed(engine, 2, 200, None, 100)
    assert isinstance(first, ActionCandidate)

    assert break_stream(engine) is None
    assert feed(engine, 4, 0, (.1, .9)) is None
    assert feed(engine, 5, 100, (.1, .9), 0) is None
    assert feed(engine, 6, 200, None, 100) is None
    assert feed(engine, 7, 220, (.1, .9)) is None
    assert feed(engine, 8, 320, (.1, .9), 220) is None
    next_action = feed(engine, 9, 420, None, 320)
    assert isinstance(next_action, ActionCandidate)
    assert next_action.interval == Interval(BASE + 220, BASE + 420)
    assert next_action.block_index > first.block_index
    assert engine.finish() is None
