from dataclasses import asdict
import json
import tracemalloc

import pytest

from sanvic.presence import PresenceEvaluator


def evaluate(labels, observations, times=None):
    evaluator, runs = PresenceEvaluator(), []
    for i, (present, observed) in enumerate(zip(labels, observations)):
        run = evaluator.update(
            i, times[i] if times is not None else i / 10, present, observed
        )
        if run is not None:
            runs.append(run)
    run = evaluator.finish()
    if run is not None:
        runs.append(run)
    return evaluator, runs


def test_presence_coverage_is_distinct_from_positive_frame_coverage_and_delivery_time():
    evaluator, runs = evaluate(
        [False, True, True, True, False, True, False],
        [True, False, True, False, False, False, False],
    )
    summary = evaluator.summary()
    assert summary["presence_runs"] == 2
    assert summary["observed_presence_runs"] == summary["missed_presence_runs"] == 1
    assert summary["presence_observation_fraction"] == 0.5
    assert summary["positive_frame_observation_fraction"] == 0.25
    assert summary["observed_frames"] == 2
    assert summary["mean_first_observation_delay_seconds"] == pytest.approx(0.1)
    assert runs[0].start_frame == 1 and runs[0].end_frame_exclusive == 4
    assert runs[0].first_observation_frame == 2
    assert runs[1].first_observation_delay_seconds is None
    assert not any(run.left_censored or run.right_censored for run in runs)


def test_clip_boundaries_are_censored_and_empty_or_missed_ratios_are_explicit():
    evaluator, runs = evaluate([True, True], [False, True])
    assert runs[0].left_censored and runs[0].right_censored
    assert evaluator.finish() is None
    assert evaluator.summary()["left_censored_runs"] == 1
    assert evaluator.summary()["right_censored_runs"] == 1
    assert evaluate([], [])[0].summary()["presence_observation_fraction"] is None
    assert (
        evaluate([True], [False])[0].summary()["mean_first_observation_delay_seconds"]
        is None
    )
    assert (
        evaluate([False], [True])[0].summary()["positive_frame_observation_fraction"]
        is None
    )
    json.dumps(asdict(runs[0]), allow_nan=False)


@pytest.mark.parametrize(
    "args",
    [
        (True, 1, True, True),
        (2, 1, True, True),
        (1, 0, True, True),
        (1, -1, True, True),
        (1, True, True, True),
        (1, float("nan"), True, True),
        (1, float("inf"), True, True),
        (1, 10**400, True, True),
        (1, 1, 1, True),
        (1, 1, True, None),
    ],
)
def test_invalid_observation_cannot_close_a_run_or_advance_state(args):
    evaluator = PresenceEvaluator()
    evaluator.update(0, 0, True, False)
    before = vars(evaluator).copy()
    with pytest.raises(ValueError):
        evaluator.update(*args)
    assert vars(evaluator) == before
    evaluator.update(1, 1, True, True)
    evaluator.finish()
    with pytest.raises(RuntimeError):
        evaluator.update(2, 2, False, False)


def test_summary_is_not_complete_before_finish_and_merge_weights_observed_runs():
    aggregate = PresenceEvaluator()
    with pytest.raises(RuntimeError):
        aggregate.summary()
    aggregate.finish()
    first, _ = evaluate([True, True, False], [False, True, False], [0, 1, 2])
    second, _ = evaluate(
        [True, False, True, True, False],
        [True, False, False, True, False],
        [0, 1, 2, 5, 6],
    )
    missing, _ = evaluate([True, False], [False, False])
    for other in (first, second, missing):
        aggregate.merge(other)
    summary = aggregate.summary()
    assert summary["presence_runs"] == 4
    assert summary["observed_presence_runs"] == 3
    assert summary["mean_first_observation_delay_seconds"] == pytest.approx(4 / 3)
    assert summary["max_first_observation_delay_seconds"] == 3
    assert summary["presence_observation_fraction"] == 0.75
    before = aggregate.summary()
    for other in (aggregate, None, PresenceEvaluator()):
        with pytest.raises(ValueError):
            aggregate.merge(other)
        assert aggregate.summary() == before


def test_large_finite_delays_do_not_overflow_the_mean_when_merging():
    first, _ = evaluate([True, True, False], [False, True, False], [0, 1e308, 1.1e308])
    other, _ = evaluate([True, True, False], [False, True, False], [0, 1e308, 1.1e308])
    first.merge(other)
    assert first.summary()["mean_first_observation_delay_seconds"] == 1e308
    json.dumps(first.summary(), allow_nan=False)


def test_many_runs_do_not_accumulate_a_frame_or_run_history():
    evaluator = PresenceEvaluator()
    tracemalloc.start()
    try:
        for i in range(20000):
            evaluator.update(i, i / 25, i % 2 == 0, i % 4 == 0)
        evaluator.finish()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 50000
    assert evaluator.summary()["presence_runs"] == 10000
    assert evaluator.summary()["observed_presence_runs"] == 5000


def test_all_short_binary_streams_match_an_independent_run_oracle():
    from itertools import product
    from statistics import mean

    for labels in product((False, True), repeat=5):
        bounds = []
        for i, label in enumerate(labels):
            if label and (i == 0 or not labels[i - 1]):
                end = i + 1
                while end < len(labels) and labels[end]:
                    end += 1
                bounds.append((i, end))
        for observed in product((False, True), repeat=5):
            evaluator, runs = evaluate(labels, observed)
            result = evaluator.summary()
            delays = []
            for start, end in bounds:
                hits = [i for i in range(start, end) if observed[i]]
                if hits:
                    delays.append((hits[0] - start) / 10)
            assert [(r.start_frame, r.end_frame_exclusive) for r in runs] == bounds
            assert result["presence_runs"] == len(bounds)
            assert result["observed_presence_runs"] == len(delays)
            assert result["observed_positive_frames"] == sum(
                a and b for a, b in zip(labels, observed)
            )
            assert result["left_censored_runs"] == int(labels[0])
            assert result["right_censored_runs"] == int(labels[-1])
            assert result["mean_first_observation_delay_seconds"] == (
                pytest.approx(mean(delays)) if delays else None
            )


def test_gap_splits_unknown_continuity_and_censors_both_sides():
    evaluator = PresenceEvaluator(max_gap_seconds=1)
    evaluator.update(0, 0, False, False)
    evaluator.update(1, 0.1, True, False)
    closed = evaluator.update(2, 2, True, True)
    assert closed.start_frame == 1 and closed.end_frame_exclusive == 2
    assert closed.end_reason == "observation_gap" and closed.right_censored
    assert not closed.left_censored
    final = evaluator.update(3, 2.1, False, False)
    assert final.start_frame == 2 and final.left_censored and not final.right_censored
    assert final.first_observation_delay_seconds == 0
    evaluator.finish()
    summary = evaluator.summary()
    assert summary["presence_runs"] == 2 and summary["observation_gaps"] == 1
    assert summary["positive_frames"] == 2 and summary["observed_presence_runs"] == 1
    other = PresenceEvaluator(max_gap_seconds=0.5)
    other.finish()
    before = evaluator.summary()
    with pytest.raises(ValueError):
        evaluator.merge(other)
    assert evaluator.summary() == before


@pytest.mark.parametrize(
    "gap", [0, -1, True, float("nan"), float("inf"), 3601, 10**400]
)
def test_presence_gap_threshold_is_finite_positive_and_nonboolean(gap):
    with pytest.raises(ValueError):
        PresenceEvaluator(max_gap_seconds=gap)


@pytest.mark.parametrize("power", [54, 60, 63])
@pytest.mark.parametrize("delay", [1., 1e150, 1e308])
def test_merge_very_unequal_groups_preserves_small_contribution(power, delay):
    from copy import deepcopy
    from fractions import Fraction

    slow, _ = evaluate([True, True], [False, True], [0., delay])
    fast, _ = evaluate([True], [True], [0.])
    # Construct synthetic summaries for equally sized, disjoint hypothetical
    # groups by doubling the counts; no claim of actual media or sessions.
    for _ in range(power):
        fast.merge(deepcopy(fast))
    reverse = deepcopy(fast)
    slow_copy = deepcopy(slow)
    slow.merge(fast)
    reverse.merge(slow_copy)
    expected = float(Fraction(delay) / (2**power + 1))
    result = slow.summary()
    assert result["mean_first_observation_delay_seconds"] == pytest.approx(
        expected, rel=2e-15, abs=0
    )
    assert result == reverse.summary()
    assert result["observed_presence_runs"] == 2**power + 1
    assert result["max_first_observation_delay_seconds"] == delay
    assert fast.summary()["mean_first_observation_delay_seconds"] == 0.
    json.dumps(result, allow_nan=False)
