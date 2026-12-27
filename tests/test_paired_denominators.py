"""Enumerate ordered bootstrap draws independently of the closed form."""

from itertools import product

import pytest

from sanvic.compare_paired_objects import _denominator_support
from sanvic.object_evaluation import Counts
from test_compare_paired_objects import _dataset, _fixture, _run


def test_every_three_group_configuration():
    empty, fp, hit, miss = Counts(), Counts(0, 1, 0), Counts(1, 0, 0), Counts(0, 0, 1)
    choices = list(product((empty, fp), repeat=2)) + list(product((hit, miss), repeat=2))
    for pairs in product(choices, repeat=3):
        metrics = _denominator_support(dict(zip("abc", pairs)))["metrics"]
        undefined = dict.fromkeys(("precision", "recall", "f1"), 0)
        for draw in product(pairs, repeat=3):
            left, right = (sum(rows, Counts()) for rows in zip(*draw))
            for key in undefined:
                undefined[key] += None in (getattr(left, key), getattr(right, key))
        for key, count in undefined.items():
            assert metrics[key]["undefined_possible"] is bool(count)
            assert metrics[key]["undefined_probability_approx"] == pytest.approx(count / 27)


def test_historical_bottle_counts_and_underflow():
    pairs = {str(i): (Counts(), Counts()) for i in range(4)}
    pairs["positive"] = Counts(4, 0, 0), Counts(2, 0, 2)
    for row in _denominator_support(pairs)["metrics"].values():
        assert row["undefined_probability_approx"] == pytest.approx(1024 / 3125)
    pairs.update({str(i): pairs["positive"] for i in range(1, 1000)})
    assert _denominator_support(pairs)["metrics"]["recall"]["undefined_possible"]


def test_full_and_common_membership_without_changing_scores():
    m, refs, a, b = _fixture()
    args = m, _dataset(refs), _dataset(a, True), _dataset(b, True)
    result = _run(*args, denominator_support=True)
    support = result.pop("denominator_support")
    assert result == _run(*args)
    assert support["full_agenda"]["group_count"] == 3
    assert support["common_export_keys"]["group_count"] == 2
    assert support == _run(*args, seed=7, resamples=1, denominator_support=True)["denominator_support"]
    with pytest.raises(ValueError):
        _run(*args, denominator_support=1)
    for rows in ([], a[:1]):
        result = _run(*args[:3], _dataset(rows, True), denominator_support=True)
        assert result["denominator_support"]["common_export_keys"] == {
            "group_count": len(rows), "metrics": {},
        }
