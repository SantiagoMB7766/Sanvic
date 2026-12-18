import pytest

from sanvic.offline_visual_crossing_trial import VisualSample, visual_crossing_trial


def trial(values, **overrides):
    rows = [VisualSample(i, i * 10, 1 if v is not None else None, v)
            for i, v in enumerate(values)]
    return run(rows, **overrides)


def run(rows, **overrides):
    params = dict(boundary_mm=0, uncertainty_mm=0, max_gap_ns=10, max_span_ns=40,
                  expected_samples=len(rows), source_closed=True)
    return visual_crossing_trial(iter(rows), **(params | overrides))


@pytest.mark.parametrize('direction', [-1, 1])
def test_single_crossing_and_ambiguous_middle(direction):
    left, right = (-3, -2), (2, 3)
    first, last = (left, right) if direction == 1 else (right, left)
    result = trial([first, first, (-1, 1), last, last])
    assert result.outcome == 'crossing'
    assert result.bracket.direction == direction
    assert (result.bracket.first_index, result.bracket.last_index) == (1, 3)
    assert (result.covered_ns, result.span_ns, result.observed, result.ambiguous) == (40, 40, 5, 1)


def test_negative_requires_definite_side_for_entire_clip():
    assert trial([(-3, -2), (-4, -1)]).outcome == 'no_crossing'
    assert trial([(-3, -2), (-1, 1), (-3, -2)]).outcome == 'abstain'
    assert trial([(-3, -2), (-2, -1)], uncertainty_mm=1).outcome == 'abstain'


@pytest.mark.parametrize('values', [[(-3, -2), (2, 3), (-3, -2)],
                                    [(-3, -2), (-1, 1), (-1, 1), (2, 3)],
                                    [(-1, 1), (-3, -2), (2, 3)],
                                    [(-3, -2), (2, 3), (-1, 1)]])
def test_multiple_overlong_or_ambiguous_endpoint(values):
    assert trial(values, max_span_ns=20).outcome == 'abstain'


@pytest.mark.parametrize('middle', [VisualSample(1, 10, None, None),
                                    VisualSample(1, 10, 2, (-1, 1)),
                                    VisualSample(1, 0, 1, (-1, 1)),
                                    VisualSample(2, 10, 1, (-1, 1))])
def test_breaks_suppress_clip_verdict(middle):
    result = run([VisualSample(0, 0, 1, (-3, -2)), middle,
                  VisualSample(3, 20, 1, (2, 3))])
    assert result.outcome == 'abstain'
    assert result.bracket is None
    assert result.covered_ns < result.span_ns


def test_lost_tail_does_not_erase_observed_exposure():
    result = trial([(-3, -2), (-3, -2), None, None])
    assert (result.outcome, result.observed, result.covered_ns, result.span_ns) == ('abstain', 2, 10, 30)


def test_incomplete_and_exact_large_pts():
    base = 2**53 + 1
    rows = [VisualSample(0, base, 1, (-3, -2)), VisualSample(1, base + 1, 1, (2, 3))]
    result = run(rows)
    assert result.bracket.first_ns == base and result.bracket.last_ns == base + 1
    assert run(rows, expected_samples=3).outcome == 'abstain'
    assert run(rows, source_closed=False).outcome == 'abstain'
    assert trial([(-3, -2)]).outcome == 'abstain'


@pytest.mark.parametrize('rows,params', [
    ([VisualSample(0, 0, None, (-3, -2))], {}),
    ([VisualSample(0, 0, True, (-3, -2))], {}),
    ([VisualSample(0, 0, 1, (2, -3))], {}),
    ([VisualSample(0, 0, 1, (0, float('nan')))], {}),
    ([VisualSample(0, 0, 1, (0, 1)), VisualSample(0, 1, 1, (0, 1))], {}),
    ([VisualSample(0, 2, 1, (0, 1)), VisualSample(1, 1, 1, (0, 1))], {}),
    ([VisualSample(0, 0, 1, (0, 1))], {'expected_samples': 4097}),
    ([VisualSample(0, 0, 1, (0, 1))], {'source_closed': 1}),
    ([VisualSample(0, 0, 1, (0, 1)), VisualSample(1, 1, 1, (0, 1))], {'expected_samples': 1}),
])
def test_invalid_inputs_fail(rows, params):
    with pytest.raises(ValueError):
        run(rows, **params)


def test_many_transitions_consume_all_rows_without_candidate():
    rows = [VisualSample(i, i * 10, 1, (2, 3) if i % 2 else (-3, -2))
            for i in range(4096)]
    result = run(rows)
    assert (result.outcome, result.reason, result.bracket) == (
        'abstain', 'ambiguous_or_multiple_crossings', None)
    assert (result.samples, result.observed, result.ambiguous) == (4096, 4096, 0)
    assert result.covered_ns == result.span_ns == 40950
    rows[-1] = VisualSample(4095, 40950, 1, (3, 2))
    with pytest.raises(ValueError, match='Reversed coordinate interval'):
        run(rows)


@pytest.mark.parametrize('bad', [{'uncertainty_mm': -1}, {'max_span_ns': True}, {'max_gap_ns': 0}])
def test_reject_bad_parameters_before_reading_source(bad):
    def source():
        pytest.fail('Invalid parameters must not read the source')
        yield
    params = dict(boundary_mm=0, uncertainty_mm=0, max_gap_ns=10, max_span_ns=40,
                  expected_samples=2, source_closed=True)
    with pytest.raises(ValueError):
        visual_crossing_trial(source(), **(params | bad))
