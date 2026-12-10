import pytest

from sanvic.offline_crossing_evaluation import Emission, Reference, Span, evaluate_trial
from sanvic.offline_crossing_replay import GeometryObservation, replay_trial
from sanvic.temporal import ObservationRef

LEFT, TOUCH, RIGHT = (-.8, -.3), (-.1, .1), (.3, .8)


def run(rows, *, label="positive", reference=None, window=Span(0, 100)):
    if label == "positive" and reference is None:
        reference = Reference(Span(30, 31), 1)
    return replay_trial("s", "g", window, label,
                        (GeometryObservation(ObservationRef("s", t, i), box, valid)
                         for i, t, box, valid in rows), reference=reference,
                        margin=.1, max_gap_ns=15, max_crossing_ns=60)


def test_crossing_and_coverage_without_extrapolation():
    trial = run([(0, 10, LEFT, True), (1, 20, TOUCH, True), (2, 30, RIGHT, True)])
    assert trial.coverage == (Span(10, 31),)
    assert trial.emissions == (Emission(10, 30, 1),)
    result = evaluate_trial(trial, tolerance_ns=0)
    assert (result.tp, result.fn, result.mandatory_violations) == (1, 0, 0)
    assert result.coverage_fraction == .21


@pytest.mark.parametrize("rows", [
    [(0, 10, LEFT, True), (1, 20, TOUCH, False), (2, 30, RIGHT, True)],
    [(0, 10, LEFT, True), (1, 20, None, True), (2, 30, RIGHT, True)],
    [(0, 10, LEFT, True), (2, 20, TOUCH, True), (3, 30, RIGHT, True)],
    [(0, 1, LEFT, True), (1, 20, TOUCH, True), (2, 30, RIGHT, True)],
    [(0, 10, LEFT, True), (1, 10, TOUCH, True), (2, 30, RIGHT, True)],
    [(0, 10, LEFT, True), (1, 20, TOUCH, True), (2, 20, TOUCH, True), (3, 30, RIGHT, True)],
    [(0, 10, LEFT, True), (1, 20, RIGHT, True)],
])
def test_gap_unknown_tie_or_jump_is_omission(rows):
    trial = run(rows)
    assert not trial.emissions
    assert evaluate_trial(trial, tolerance_ns=0).fn == 1


def test_coverage_preserves_gap_and_reanchors():
    trial = run([(0, 0, LEFT, True), (1, 10, LEFT, True), (3, 20, LEFT, True),
                 (4, 25, TOUCH, True), (5, 30, RIGHT, True)])
    assert trial.coverage == (Span(0, 11), Span(20, 31))
    assert trial.emissions == (Emission(20, 30, 1),)


def test_ambiguous_keeps_unsafe_emission_for_audit():
    trial = run([(0, 10, LEFT, True), (1, 20, TOUCH, True), (2, 30, RIGHT, True)], label="ambiguous")
    assert not trial.coverage and len(trial.emissions) == 1
    result = evaluate_trial(trial, tolerance_ns=0)
    assert result.ambiguous_emissions == result.mandatory_violations == 1


def test_negative_return_no_false_positive():
    trial = run([(0, 10, LEFT, True), (1, 20, TOUCH, True), (2, 30, LEFT, True)], label="negative")
    assert trial.coverage == (Span(10, 31),) and not trial.emissions
    assert evaluate_trial(trial, tolerance_ns=0).negative_fp == 0


def test_reverse_direction_not_matching_reference():
    trial = run([(0, 10, RIGHT, True), (1, 20, TOUCH, True), (2, 30, LEFT, True)])
    assert trial.emissions == (Emission(10, 30, -1),)
    result = evaluate_trial(trial, tolerance_ns=0)
    assert (result.fp_known, result.fn) == (1, 1)


def test_empty_or_one_observation_has_no_duration():
    for rows in ([], [(0, 10, LEFT, True)]):
        trial = run(rows)
        assert not trial.coverage and not trial.emissions


@pytest.mark.parametrize("rows", [
    [(0, 100, LEFT, True)], [(0, 10, LEFT, 1)], [(0, 10, (1, -1), True)],
    [(1, 10, LEFT, True), (0, 20, TOUCH, True)],
    [(0, 20, LEFT, True), (1, 10, TOUCH, True)],
])
def test_bad_input_rejected(rows):
    with pytest.raises(ValueError):
        run(rows)


def test_max_timestamp_endpoint_does_not_overflow():
    end = 2**63-1
    trial = run([(0, end-3, LEFT, True), (1, end-2, TOUCH, True), (2, end-1, RIGHT, True)],
                window=Span(end-3, end), reference=Reference(Span(end-1, end), 1))
    assert trial.coverage == (Span(end-3, end),)
    assert evaluate_trial(trial, tolerance_ns=0).tp == 1
