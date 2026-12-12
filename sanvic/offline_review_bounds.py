"""Exact finite-population bounds for partially reviewed binary attributes."""

from dataclasses import dataclass
from fractions import Fraction

_MAX_GROUPS = 128
_MAX_GROUP_SIZE = 1_000_000


@dataclass(frozen=True, slots=True)
class ReviewCounts:
    positive: int
    negative: int
    unreviewed: int

    def __post_init__(self) -> None:
        counts = (self.positive, self.negative, self.unreviewed)
        if any(type(n) is not int or not 0 <= n <= _MAX_GROUP_SIZE for n in counts):
            raise ValueError('Expected bounded nonnegative integer counts')
        if not 1 <= sum(counts) <= _MAX_GROUP_SIZE:
            raise ValueError('Group population outside budget')

    @property
    def total(self) -> int:
        return self.positive + self.negative + self.unreviewed


@dataclass(frozen=True, slots=True)
class ReviewBounds:
    groups: int
    positive: int
    negative: int
    unreviewed: int
    micro: tuple[Fraction, Fraction]
    macro: tuple[Fraction, Fraction]
    reviewed_fraction: Fraction
    reviewed_positive_fraction: Fraction | None


def summarize_review_bounds(groups: dict[str, ReviewCounts]) -> ReviewBounds:
    """Return sharp completion bounds for a fixed, declared finite population.

    Each group must be disjoint, exhaustive, and counted once by the caller.
    Reviewed binary outcomes must be correct for the declared attribute. No
    random sampling, independence, missingness mechanism or generalization
    is assumed. The reviewed-only fraction is descriptive, not an estimator.
    """
    if type(groups) is not dict or not 1 <= len(groups) <= _MAX_GROUPS:
        raise ValueError('Group count outside budget')
    p = n = u = 0
    macro_lower = macro_width = Fraction(0)
    for key, counts in groups.items():
        if type(key) is not str or not 1 <= len(key) <= 256 or type(counts) is not ReviewCounts:
            raise ValueError('Invalid group identifier or counts')
        p += counts.positive
        n += counts.negative
        u += counts.unreviewed
        size = counts.total
        macro_lower += Fraction(counts.positive, size)
        macro_width += Fraction(counts.unreviewed, size)
    total = p + n + u
    reviewed = p + n
    g = len(groups)
    return ReviewBounds(
        g, p, n, u,
        (Fraction(p, total), Fraction(p + u, total)),
        (macro_lower / g, (macro_lower + macro_width) / g),
        Fraction(reviewed, total),
        Fraction(p, reviewed) if reviewed else None,
    )
