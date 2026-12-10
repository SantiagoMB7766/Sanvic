from dataclasses import replace

import pytest

from sanvic.offline_crossing_evaluation import (
    Emission, Reference, Span, Trial, evaluate_trial, evaluate_windows,
)


def positive(**changes):
    return replace(Trial("s", "g", Span(0, 100), "positive", (Span(0, 100),), (),
                         Reference(Span(40, 50), 1)), **changes)


def score(trial, tolerance=0):
    return evaluate_trial(trial, tolerance_ns=tolerance)


def test_first_match_duplicates_wrong_direction_and_late():
    result = score(positive(emissions=(Emission(10, 42, -1), Emission(10, 44, 1),
                                      Emission(12, 45, 1), Emission(50, 80, 1))))
    assert (result.tp, result.fp_known, result.fn, result.duplicates) == (1, 3, 0, 1)
    assert result.precision_known == .25 and result.recall == 1
    assert result.delay_upper_ns == (4,)


@pytest.mark.parametrize("end,tolerance,expected", [(39, 0, 0), (40, 0, 1), (49, 0, 1),
    (50, 0, 0), (39, 1, 1), (50, 1, 1), (51, 1, 0)])
def test_half_open_matching(end, tolerance, expected):
    result = score(positive(emissions=(Emission(5, end, 1),)), tolerance)
    assert result.tp == expected and result.fn == 1-expected and result.fp_known == 1-expected


def test_missing_coverage_counts_omission_not_success():
    result = score(positive(coverage=()))
    assert (result.tp, result.fn, result.coverage_fraction, result.recall) == (0, 1, 0, 0)
    assert result.precision_known is None and result.delay_quantile_ns(95, include_missed=True) is None


def test_emission_across_gap_or_at_coverage_end_is_violation():
    result = score(positive(coverage=(Span(0, 30), Span(40, 45)),
                            emissions=(Emission(10, 42, 1), Emission(40, 45, 1))))
    assert (result.tp, result.fp_known, result.fn, result.mandatory_violations) == (0, 2, 1, 2)
    assert result.evaluable_ns == 35


def test_adjacent_coverage_is_continuous():
    result = score(positive(coverage=(Span(0, 30), Span(30, 50)), emissions=(Emission(10, 42, 1),)))
    assert result.tp == 1 and result.coverage_fraction == .5


def test_negative_rate_and_ambiguous_distinct():
    hour = 3_600_000_000_000
    negative = Trial("a", "g1", Span(0, hour), "negative", (Span(0, hour//2),),
                     (Emission(0, 10, 1), Emission(hour//2, hour//2+1, 1)))
    ambiguous = Trial("b", "g2", Span(0, 100), "ambiguous", (), (Emission(0, 10, 1),))
    total, groups = evaluate_windows(iter((negative, ambiguous)), tolerance_ns=0)
    assert total.fp_known == 2 and total.negative_fp_per_hour == 4
    assert total.ambiguous_emissions == 1 and total.mandatory_violations == 2
    assert groups["g2"].negative_fp_per_hour is None and groups["g2"].precision_known is None
    assert total.scheduled_ns == hour + 100 and total.evaluable_ns == hour//2


def test_no_evaluable_negative_rate_undefined_even_with_alert():
    result = score(Trial("s", "g", Span(0, 100), "negative", (), (Emission(0, 10, 1),)))
    assert result.negative_fp == 1 and result.negative_fp_per_hour is None


def test_quantile_includes_omissions_and_groups():
    trials = [positive(session=f"s{i:02}", group="a" if i < 10 else "b",
                       emissions=(Emission(10, 44, 1),) if i < 18 else ()) for i in range(20)]
    total, groups = evaluate_windows(trials, tolerance_ns=0)
    assert (total.tp, total.fn, total.recall) == (18, 2, .9)
    assert total.delay_quantile_ns(95, include_missed=False) == 4
    assert total.delay_quantile_ns(90, include_missed=True) == 4
    assert total.delay_quantile_ns(95, include_missed=True) is None
    assert groups["a"].tp == 10 and groups["b"].fn == 2


def test_empty_summary_and_extreme_integer_timestamp():
    total, groups = evaluate_windows([], tolerance_ns=0)
    assert not groups and total.windows == 0 and total.coverage_fraction is None
    end = 2**63-1
    trial = Trial("s", "g", Span(end-100, end), "positive", (Span(end-100, end),),
                  (Emission(end-10, end-1, 1),), Reference(Span(end-2, end), 1))
    assert score(trial, 1).delay_upper_ns == (1,)


@pytest.mark.parametrize("changes", [{"coverage": (Span(0, 50), Span(49, 80))},
    {"coverage": (Span(90, 101),)}, {"emissions": (Emission(90, 100, 1),)},
    {"emissions": (Emission(0, 60, 1), Emission(0, 50, 1))},
    {"reference": None}, {"label": "negative"}, {"group": ""},
    {"reference": Reference(Span(99, 101), 1)}])
def test_invalid_trials(changes):
    with pytest.raises(ValueError):
        positive(**changes)


@pytest.mark.parametrize("trials", [
    (positive(), positive()),
    (positive(session="b"), positive(session="a")),
    (positive(), Trial("s", "other", Span(100, 200), "negative", (), ())),
])
def test_reject_double_exposure_or_group_switch(trials):
    with pytest.raises(ValueError):
        evaluate_windows(trials, tolerance_ns=0)


@pytest.mark.parametrize("value", [-1, True, 1.0, 2**63])
def test_invalid_tolerance(value):
    with pytest.raises(ValueError):
        evaluate_windows([], tolerance_ns=value)


def test_invalid_direction_and_span():
    with pytest.raises(ValueError):
        Emission(0, 1, True)
    with pytest.raises(ValueError):
        Span(0, 0)
    with pytest.raises(ValueError):
        Trial("s", "g", Span(0, 10), "ambiguous", (Span(0, 5),), ())
