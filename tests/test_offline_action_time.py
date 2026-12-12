from itertools import product

import pytest

from sanvic.offline_action_time import ActionTimeSegmenter, ActionTimeSettings
from sanvic.temporal import ObservationRef


def settings(**overrides):
    values = dict(classes=3, min_score=.5, min_margin=.25, min_span_ns=10,
                  min_observations=2, max_gap_ns=20)
    return ActionTimeSettings(**(values | overrides))


SCORES = {0: (.75, .25, 0), 1: (.25, .75, 0), 2: (0, .25, .75),
          None: None, 'tie': (.75, .75, 0)}


def ref(i, t=None, session='s'):
    return ObservationRef(session, i * 10 if t is None else t, i)


def test_causal_confirmation_and_close():
    segmenter = ActionTimeSegmenter(settings())
    assert segmenter.update(ref(0), SCORES[0]).confirmed is None
    confirmed = segmenter.update(ref(1), SCORES[0]).confirmed
    assert (confirmed.label, confirmed.first, confirmed.confirmation) == (0, ref(0), ref(1))
    assert segmenter.update(ref(2), SCORES[0]).confirmed is None
    closed = segmenter.update(ref(3), SCORES[1]).completed
    assert (closed.action, closed.last, closed.observations, closed.reason) == (
        confirmed, ref(2), 3, 'change')
    assert segmenter.update(ref(4), SCORES[1]).confirmed.label == 1
    assert segmenter.finish().last == ref(4)
    assert segmenter.finish() is None
    with pytest.raises(RuntimeError):
        segmenter.update(ref(5), SCORES[1])


@pytest.mark.parametrize('bad', [None, 'tie'])
def test_abstention_breaks_same_label(bad):
    segmenter = ActionTimeSegmenter(settings())
    segmenter.update(ref(0), SCORES[0])
    segmenter.update(ref(1), SCORES[0])
    assert segmenter.update(ref(2), SCORES[bad]).completed.reason == 'uncertain'
    assert segmenter.update(ref(3), SCORES[0]).confirmed is None
    assert segmenter.finish() is None


def test_gaps_and_timestamp_ties():
    segmenter = ActionTimeSegmenter(settings())
    segmenter.update(ref(0), SCORES[0])
    assert segmenter.update(ref(1, 0), SCORES[0]).confirmed is None
    assert segmenter.update(ref(2, 20), SCORES[0]).confirmed is not None
    closed = segmenter.update(ref(3, 41), SCORES[0]).completed
    assert (closed.last.timestamp_ns, closed.observations, closed.reason) == (20, 2, 'gap')
    assert segmenter.update(ref(4, 51), SCORES[0]).confirmed is not None
    closed = segmenter.update(ref(5, 51), SCORES[1]).completed
    assert (closed.last.frame_index, closed.reason) == (4, 'timestamp_conflict')
    assert segmenter.update(ref(6, 51), SCORES[1]).confirmed is None
    assert segmenter.update(ref(7, 61), SCORES[1]).confirmed is None
    assert segmenter.finish() is None


@pytest.mark.parametrize('overrides', [dict(classes=1), dict(classes=33), dict(classes=True),
                         dict(min_score=0), dict(min_margin=float('nan')),
                         dict(min_span_ns=0), dict(min_observations=1), dict(max_gap_ns=True)])
def test_invalid_settings(overrides):
    with pytest.raises(ValueError):
        settings(**overrides)


@pytest.mark.parametrize('bad', [(1, 0), (1, 0, False), (1, 0, float('inf')),
                         (1, 0, -1), [1, 0, 0]])
def test_invalid_input_leaves_state_unchanged(bad):
    segmenter = ActionTimeSegmenter(settings())
    segmenter.update(ref(0), SCORES[0])
    with pytest.raises(ValueError):
        segmenter.update(ref(1), bad)
    assert segmenter.update(ref(1), SCORES[0]).confirmed is not None


@pytest.mark.parametrize('bad', [ref(0), ref(1, 0, 'other'), ref(2, 0)])
def test_invalid_order_or_session(bad):
    segmenter = ActionTimeSegmenter(settings())
    segmenter.update(ref(1), SCORES[0])
    with pytest.raises(ValueError):
        segmenter.update(bad, SCORES[0])
    assert segmenter.update(ref(2), SCORES[0]).confirmed is not None


def test_independent_batch_oracle():
    # The reference partitions the generated symbols, not model predictions.
    # Exhaustive 5^5 sequences, including two distinct abstention inputs.
    from itertools import groupby

    for symbols in product(SCORES, repeat=5):
        expected = []
        for label, group in groupby(enumerate(symbols), key=lambda x: x[1]):
            indexes = [i for i, _ in group]
            if type(label) is int and len(indexes) >= 2:
                expected.append((label, indexes[0], indexes[1], indexes[-1], len(indexes)))
        segmenter = ActionTimeSegmenter(settings())
        closed = []
        confirmations = []
        for i, symbol in enumerate(symbols):
            update = segmenter.update(ref(i), SCORES[symbol])
            if update.confirmed is not None:
                confirmations.append(update.confirmed)
            if update.completed is not None:
                closed.append(update.completed)
        last = segmenter.finish()
        if last is not None:
            closed.append(last)
        actual = [(run.action.label, run.action.first.frame_index,
                   run.action.confirmation.frame_index, run.last.frame_index,
                   run.observations) for run in closed]
        assert actual == expected
        assert confirmations == [run.action for run in closed]


def test_support_requires_both_time_and_count():
    segmenter = ActionTimeSegmenter(settings(min_span_ns=25, min_observations=3))
    for i, t in enumerate((0, 10, 20)):
        assert segmenter.update(ref(i, t), SCORES[2]).confirmed is None
    assert segmenter.update(ref(3, 25), SCORES[2]).confirmed is not None
    assert segmenter.finish().observations == 4
