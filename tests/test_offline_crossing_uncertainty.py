from dataclasses import replace
from random import Random

import pytest

from sanvic.offline_crossing_evaluation import Metrics
from sanvic.offline_crossing_uncertainty import group_sensitivity


def group(tp, fn, fp=0, exposure=100, covered=100, negative_fp=0, negative_ns=0):
    return Metrics(tp=tp, fn=fn, positive_windows=tp+fn, fp_known=fp,
                   scheduled_ns=exposure, evaluable_ns=covered,
                   negative_fp=negative_fp, negative_evaluable_ns=negative_ns)


def test_pooled_ratio_not_mean_and_loo():
    x = group_sensitivity({'big': group(90, 0), 'small': group(0, 10)}, replicates=100, seed=7)
    m = x.metrics['recall']
    assert m.point == .9
    assert m.leave_one_out == (('big', 0.), ('small', 1.))
    assert m.percentile_95 == (0., 1.)
    assert m.bootstrap_defined == 100 and not m.bootstrap_undefined


def test_exact_random_draws_and_rank():
    groups = {'a': group(1, 3), 'b': group(3, 0), 'c': group(2, 1)}
    counts = [(1, 4), (3, 3), (2, 3)]
    rng = Random(42)
    ratios = []
    for _ in range(41):
        draw = [counts[rng.randrange(3)] for _ in range(3)]
        ratios.append(sum(n for n, _ in draw)/sum(d for _, d in draw))
    ratios.sort()
    m = group_sensitivity(groups, replicates=41, seed=42).metrics['recall']
    assert m.percentile_95 == (ratios[1], ratios[39])


def test_undefined_draws_not_dropped_to_make_interval():
    x = group_sensitivity({'a': group(1, 0), 'b': group(0, 0)}, replicates=100, seed=3)
    m = x.metrics['recall']
    assert m.point == 1 and m.leave_one_out == (('a', None), ('b', 1.))
    assert m.bootstrap_undefined > 0 and m.bootstrap_defined + m.bootstrap_undefined == 100
    assert m.percentile_95 is None
    assert x.metrics['negative_fp_per_hour'].bootstrap_undefined == 100


@pytest.mark.parametrize('groups', [{}, {'a': group(1, 0)}])
def test_insufficient_groups(groups):
    x = group_sensitivity(groups, replicates=10, seed=0)
    assert x.executed_replicates == 0
    assert all(m.percentile_95 is None and m.bootstrap_defined == m.bootstrap_undefined == 0
               for m in x.metrics.values())


def test_order_invariant_and_seeded():
    groups = {'b': group(3, 1), 'a': group(1, 3), 'c': group(0, 1)}
    assert group_sensitivity(groups, replicates=101, seed=3) == group_sensitivity(
        dict(reversed(list(groups.items()))), replicates=101, seed=3)


def test_coverage_and_rate_use_exposure():
    h = 3_600_000_000_000
    groups = {'a': group(0, 0, 2, h, h, 2, h),
              'b': group(0, 0, 0, 9*h, 4*h, 0, 4*h)}
    x = group_sensitivity(groups, replicates=100, seed=1)
    assert x.metrics['coverage_fraction'].point == .5
    assert x.metrics['negative_fp_per_hour'].point == .4
    assert x.metrics['negative_fp_per_hour'].leave_one_out == (('a', 0.), ('b', 2.))
    assert x.metrics['precision_known'].point == 0


@pytest.mark.parametrize('replicates,seed', [(0, 1), (10001, 1), (True, 1), (1, -1), (1, True), (1, 2**63)])
def test_invalid_budget(replicates, seed):
    with pytest.raises(ValueError):
        group_sensitivity({}, replicates=replicates, seed=seed)


def test_work_and_group_caps():
    with pytest.raises(ValueError):
        group_sensitivity({str(i): group(1, 0) for i in range(129)}, replicates=1, seed=1)
    with pytest.raises(ValueError):
        group_sensitivity({str(i): group(1, 0) for i in range(101)}, replicates=10000, seed=1)


@pytest.mark.parametrize('value', [replace(group(1, 0), fn=1), replace(group(1, 0), tp=True),
    replace(group(1, 0), evaluable_ns=101), replace(group(1, 0), negative_fp=1),
    replace(group(1, 0), scheduled_ns=2**63), None])
def test_invalid_support(value):
    with pytest.raises(ValueError):
        group_sensitivity({'a': value}, replicates=10, seed=0)


def test_invalid_group_name():
    with pytest.raises(ValueError):
        group_sensitivity({'': group(1, 0)}, replicates=1, seed=1)


def test_all_metrics_preserve_exact_seeded_draws_with_large_supports():
    n = 2**60
    groups = {'c': group(n, 2, n, 3*n, 2*n, n, n),
              'a': group(0, 0, 0, 0, 0),
              'b': group(3, 5, 2, 20, 10, 1, 5)}
    rows = [(0, 0, 0, 0, 0, 0, 0),
            (3, 5, 8, 10, 20, 3_600_000_000_000, 5),
            (n, 2*n, n+2, 2*n, 3*n, n*3_600_000_000_000, n)]
    rng = Random(501)
    expected = [[] for _ in range(4)]
    for _ in range(97):
        draw = [rows[rng.randrange(3)] for _ in range(3)]
        tp, predicted, positives, covered, scheduled, alerts, negative = map(sum, zip(*draw, strict=True))
        for i, (num, den) in enumerate(((tp, predicted), (tp, positives),
                                       (covered, scheduled), (alerts, negative))):
            if den:
                expected[i].append(num / den)
    result = group_sensitivity(groups, replicates=97, seed=501)
    for name, values in zip(('precision_known', 'recall', 'coverage_fraction',
                             'negative_fp_per_hour'), expected, strict=True):
        metric = result.metrics[name]
        assert metric.bootstrap_defined == len(values)
        assert metric.bootstrap_undefined == 97-len(values)
        values.sort()
        assert metric.percentile_95 == ((values[2], values[94]) if len(values) == 97 else None)
