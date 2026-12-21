from dataclasses import replace
from itertools import product

import pytest

from sanvic.offline_crossing_evaluation import Metrics, Reference, Span, Trial
from sanvic.offline_crossing_uncertainty import DelayQuantiles, delay_sensitivity
from sanvic.offline_physical_trial import assess_physical


def counts(delays, missed=0):
    return Metrics(tp=len(delays), fn=missed, positive_windows=len(delays) + missed,
                   delay_upper_ns=tuple(delays))


def test_p95_threshold_moves_when_an_origin_is_removed():
    groups = {"a": counts([1] * 18), "b": counts([3]), "c": counts([], 1)}
    report = delay_sensitivity(groups, percentile=95)
    assert report.point == DelayQuantiles(19, 1, 3, 3)
    assert report.leave_one_out == {
        "a": DelayQuantiles(1, 1, 3, None),
        "b": DelayQuantiles(18, 1, 1, None),
        "c": DelayQuantiles(19, 0, 3, 3),
    }


def test_missing_physical_session_is_not_an_empty_sample():
    plan = Trial("s", "g", Span(0, 100), "positive", (), (), Reference(Span(30, 40), 1))
    result = assess_physical([plan], [], tolerance_ns=0).delay_by_group(percentile=50)
    assert result.point == DelayQuantiles(0, 1, None, None)
    assert result.leave_one_out["g"] == DelayQuantiles(0, 0, None, None)


def test_all_ranks_against_rebuilding_each_sample_with_the_original_evaluator():
    choices = (counts([]), counts([], 2), counts([-4, 0, 0]), counts([7, -4], 1))
    for sample in product(choices, repeat=3):
        groups = dict(zip("cba", sample))
        for p in range(1, 101):
            result = delay_sensitivity(groups, percentile=p)
            for excluded in (None, "a", "b", "c"):
                kept = [v for k, v in groups.items() if k != excluded]
                pooled = counts([d for v in kept for d in v.delay_upper_ns],
                                sum(v.fn for v in kept))
                got = result.point if excluded is None else result.leave_one_out[excluded]
                assert got == DelayQuantiles(
                    pooled.tp, pooled.fn,
                    pooled.delay_quantile_ns(p, include_missed=False),
                    pooled.delay_quantile_ns(p, include_missed=True),
                )


@pytest.mark.parametrize("p", [True, 0, 101, 1.0])
def test_bad_rank(p):
    with pytest.raises(ValueError):
        delay_sensitivity({}, percentile=p)


@pytest.mark.parametrize("changes", [
    dict(delay_upper_ns=(True,)), dict(delay_upper_ns=[2]), dict(tp=True),
    dict(fn=-1), dict(positive_windows=2), dict(delay_upper_ns=()),
    dict(delay_upper_ns=(-2**63,)),
])
def test_bad_support(changes):
    with pytest.raises(ValueError):
        delay_sensitivity({"a": replace(counts([1]), **changes)}, percentile=95)
