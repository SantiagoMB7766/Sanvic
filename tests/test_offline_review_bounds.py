from fractions import Fraction
from itertools import product

import pytest

from sanvic.offline_review_bounds import ReviewCounts, summarize_review_bounds


def test_unequal_groups():
    result = summarize_review_bounds({'a': ReviewCounts(1, 0, 0), 'b': ReviewCounts(0, 1, 8)})
    assert (result.groups, result.positive, result.negative, result.unreviewed) == (2, 1, 1, 8)
    assert result.micro == (Fraction(1, 10), Fraction(9, 10))
    assert result.macro == (Fraction(1, 2), Fraction(17, 18))
    assert result.reviewed_fraction == Fraction(1, 5)
    assert result.reviewed_positive_fraction == Fraction(1, 2)


def test_no_reviews():
    result = summarize_review_bounds({'a': ReviewCounts(0, 0, 4)})
    assert result.micro == result.macro == (Fraction(0), Fraction(1))
    assert result.reviewed_fraction == 0
    assert result.reviewed_positive_fraction is None


def test_complete_reviews():
    result = summarize_review_bounds({'a': ReviewCounts(2, 1, 0)})
    assert result.micro == result.macro == (Fraction(2, 3), Fraction(2, 3))
    assert result.reviewed_fraction == 1
    assert result.reviewed_positive_fraction == Fraction(2, 3)


def test_exact_sharp_bounds_exhaustive():
    counts = [ReviewCounts(p, n, u) for p, n, u in product(range(4), repeat=3) if 1 <= p + n + u <= 3]
    pairs = completions = 0
    for a, b in product(counts, repeat=2):
        result = summarize_review_bounds({'a': a, 'b': b})
        micro, macro = [], []
        for bits in product((0, 1), repeat=a.unreviewed + b.unreviewed):
            x = a.positive + sum(bits[:a.unreviewed])
            y = b.positive + sum(bits[a.unreviewed:])
            micro.append(Fraction(x + y, a.total + b.total))
            macro.append((Fraction(x, a.total) + Fraction(y, b.total)) / 2)
            completions += 1
        assert result.micro == (min(micro), max(micro))
        assert result.macro == (min(macro), max(macro))
        pairs += 1
    assert pairs == 361
    assert completions == 1681


def test_order_invariance_and_large_counts():
    groups = {str(i): ReviewCounts(1, 999_998 - i, i + 1) for i in range(128)}
    result = summarize_review_bounds(groups)
    assert result == summarize_review_bounds(dict(reversed(list(groups.items()))))
    assert result.groups == 128
    assert result.micro == result.macro
    assert result.micro[0] == Fraction(1, 1_000_000)
    assert result.micro[1] == Fraction(131, 2_000_000)


@pytest.mark.parametrize('counts', [(-1, 1, 1), (0, 0, 0), (True, 1, 1), (1.0, 1, 1),
                                    (1_000_001, 0, 0), (1_000_000, 1, 0)])
def test_invalid_counts(counts):
    with pytest.raises(ValueError):
        ReviewCounts(*counts)


@pytest.mark.parametrize('groups', [{}, {'': ReviewCounts(1, 0, 0)},
                                    {1: ReviewCounts(1, 0, 0)}, {'a': (1, 0, 0)},
                                    {'x' * 257: ReviewCounts(1, 0, 0)}, [],
                                    {str(i): ReviewCounts(1, 0, 0) for i in range(129)}])
def test_invalid_groups(groups):
    with pytest.raises(ValueError):
        summarize_review_bounds(groups)
