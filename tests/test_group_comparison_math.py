from itertools import product
import random

import pytest

from sanvic.group_comparison_math import compare_group_counts
from sanvic.object_evaluation import Counts


def _oracle(pairs):
    a = Counts(*(sum(getattr(p[0], k) for p in pairs) for k in (
        "true_positives", "false_positives", "false_negatives"
    )))
    b = Counts(*(sum(getattr(p[1], k) for p in pairs) for k in (
        "true_positives", "false_positives", "false_negatives"
    )))
    return {
        k: None if getattr(a, k) is None or getattr(b, k) is None
        else getattr(b, k) - getattr(a, k)
        for k in ("precision", "recall", "f1")
    }


def test_micro_and_leave_one_out_against_resumming():
    rng = random.Random(199)
    for n, _ in product(range(2, 12), range(30)):
        pairs = {}
        for i in range(n):
            support = rng.randrange(20)
            a, b = rng.randrange(support + 1), rng.randrange(support + 1)
            pairs[str(i)] = (
                Counts(a, rng.randrange(10), support - a),
                Counts(b, rng.randrange(10), support - b),
            )
        report = compare_group_counts(pairs, seed=4, resamples=3)
        assert report["delta"] == _oracle(list(pairs.values()))
        for key in pairs:
            assert report["leave_one_group_out"][key] == _oracle(
                [p for k, p in pairs.items() if k != key]
            )


def test_paired_bootstrap_order_reproducibility_and_exact_zero():
    groups = {"z": (Counts(1, 0, 0), Counts(1, 0, 0)),
              "a": (Counts(10, 4, 2), Counts(10, 4, 2))}
    result = compare_group_counts(groups, seed=21, resamples=100)
    assert result == compare_group_counts(
        dict(reversed(list(groups.items()))), seed=21, resamples=100
    )
    for metric in result["bootstrap"]["metrics"].values():
        assert metric == {"defined": 100, "undefined": 0, "percentile_95": [0.0, 0.0]}


def test_paired_bootstrap_matches_explicit_resampling_oracle():
    groups = {"a": (Counts(1, 1, 2), Counts(3, 0, 0)),
              "b": (Counts(8, 0, 1), Counts(3, 4, 6)),
              "c": (Counts(2, 1, 0), Counts(1, 3, 1))}
    rng = random.Random(42)
    pairs = [groups[k] for k in sorted(groups)]
    # 41 draws gives integer type-7 quantile ranks 1 and 39.
    expected = [_oracle([pairs[rng.randrange(3)] for _ in range(3)]) for _ in range(41)]
    result = compare_group_counts(groups, seed=42, resamples=41)
    for key in ("precision", "recall", "f1"):
        values = sorted(row[key] for row in expected)
        assert result["bootstrap"]["metrics"][key]["percentile_95"] == [values[1], values[39]]


def test_undefined_and_single_group_are_not_zero_or_an_interval():
    groups = {"a": (Counts(), Counts()), "b": (Counts(1), Counts(1))}
    report = compare_group_counts(groups, seed=5, resamples=100)
    for metric in report["bootstrap"]["metrics"].values():
        assert 0 < metric["undefined"] < 100
        assert metric["percentile_95"] is None
    single = compare_group_counts({"a": groups["a"]}, seed=5, resamples=100)
    assert single["delta"]["recall"] is None
    assert single["bootstrap"]["attempted"] == 0
    assert single["leave_one_group_out"] == {}


@pytest.mark.parametrize("groups, seed, resamples", [
    ({}, 0, 10),
    ({"a": (Counts(1), Counts())}, 0, 10),
    ({"a": (Counts(-1), Counts(-1))}, 0, 10),
    ({"a": (Counts(True), Counts(1))}, 0, 10),
    ({"a": (Counts(), Counts())}, True, 10),
    ({"a": (Counts(), Counts())}, 0, True),
    ({"a": (Counts(), Counts())}, 0, 10001),
    ({str(i): (Counts(), Counts()) for i in range(101)}, 0, 10000),
])
def test_invalid_inputs(groups, seed, resamples):
    with pytest.raises(ValueError):
        compare_group_counts(groups, seed=seed, resamples=resamples)


@pytest.mark.parametrize("seed,resamples", [(0, 1), (17, 40), (42, 41), (99, 127)])
def test_bootstrap_exact_parity_mixed_support_and_large_integers(seed, resamples):
    # Some metrics can be undefined; huge counts guard against an accidental
    # conversion to machine-width integers or float accumulation.
    big = 10**80
    groups = {
        "empty": (Counts(), Counts()),
        "fp": (Counts(0, 3, 0), Counts()),
        "miss": (Counts(0, 0, 1), Counts(1, 0, 0)),
        "huge": (Counts(big, 2, big), Counts(big + 1, big, big - 1)),
        "mixed": (Counts(3, 8, 2), Counts(1, 5, 4)),
    }
    rng = random.Random(seed)
    pairs = [groups[k] for k in sorted(groups)]
    expected = [
        _oracle([pairs[rng.randrange(len(pairs))] for _ in pairs])
        for _ in range(resamples)
    ]
    report = compare_group_counts(groups, seed=seed, resamples=resamples)
    for key in ("precision", "recall", "f1"):
        values = sorted(row[key] for row in expected if row[key] is not None)
        interval = None
        if len(values) == resamples:
            interval = []
            for numerator in (1, 39):
                lo, rem = divmod((len(values) - 1) * numerator, 40)
                hi = min(lo + 1, len(values) - 1)
                interval.append(values[lo] + (values[hi] - values[lo]) * rem / 40)
        assert report["bootstrap"]["metrics"][key] == {
            "defined": len(values),
            "undefined": resamples - len(values),
            "percentile_95": interval,
        }
