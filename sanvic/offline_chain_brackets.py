"""Conditional temporal brackets for already linked point hypotheses."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

_MAX_NS = (1 << 63)-1


def _number(value):
    if type(value) not in (int, float) or not -1e9 <= value <= 1e9 or not isfinite(value):
        raise ValueError('Invalid coordinate or uncertainty')
    return Fraction(value)


@dataclass(frozen=True, slots=True)
class ChainSample:
    index: int
    timestamp_ns: int
    coordinate_mm: tuple[float, float] | None


@dataclass(frozen=True, slots=True)
class ChainBracket:
    first_index: int
    last_index: int
    first_ns: int
    last_ns: int
    direction: int


def conditional_brackets(
    samples: Iterable[ChainSample], *, boundary_mm: float, uncertainty_mm: float,
    max_gap_ns: int, max_span_ns: int,
) -> tuple[ChainBracket, ...]:
    """Return consecutive opposite definite-side transitions within a chain.

    Unknown coordinates, missing indices and excessive time gaps break the
    chain. A known interval that overlaps the boundary is not a loss, but
    does not establish a side or contact. Strict signs use exact comparisons
    of the supplied binary64 values and additional symmetric uncertainty.
    Caller supplies linkage and metric intervals; nothing here certifies
    material identity, contact, physical continuity, calibration or events.
    """
    boundary, extra = _number(boundary_mm), _number(uncertainty_mm)
    if (extra < 0 or type(max_gap_ns) is not int or type(max_span_ns) is not int
            or not 0 < max_gap_ns <= _MAX_NS or not 0 < max_span_ns <= _MAX_NS):
        raise ValueError('Invalid bracket parameters')
    left, right = boundary-extra, boundary+extra
    previous = last = None
    result = []
    for row in samples:
        if (type(row) is not ChainSample or type(row.index) is not int
                or type(row.timestamp_ns) is not int or not 0 <= row.index <= _MAX_NS
                or not 0 <= row.timestamp_ns <= _MAX_NS):
            raise ValueError('Invalid chain sample')
        if previous is not None:
            gap = row.timestamp_ns-previous.timestamp_ns
            if row.index <= previous.index or gap < 0:
                raise ValueError('Invalid chain order')
            if row.index != previous.index+1 or not 0 < gap <= max_gap_ns:
                last = None
        previous = row
        if row.coordinate_mm is None:
            last = None
            continue
        if type(row.coordinate_mm) is not tuple or len(row.coordinate_mm) != 2:
            raise ValueError('Invalid coordinate interval')
        lo, hi = map(_number, row.coordinate_mm)
        if lo > hi:
            raise ValueError('Reversed coordinate interval')
        side = -1 if hi < left else 1 if lo > right else 0
        if not side:
            continue
        if last is not None:
            old, old_side = last
            if old_side != side and row.timestamp_ns-old.timestamp_ns <= max_span_ns:
                result.append(ChainBracket(old.index, row.index, old.timestamp_ns,
                                           row.timestamp_ns, side))
        last = row, side
    return tuple(result)
