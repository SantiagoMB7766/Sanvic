"""Conditional contact-error bounds and grouped diagnostic radius profiles."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import accumulate
from typing import Literal

from .offline_contact_error import ContactMaskError

_RADII = 33
_MAX_ERROR = 4095


@dataclass(frozen=True, slots=True)
class ReferenceError:
    """Externally justified upper bounds on directed distances in pixel units."""

    reference_to_truth_px: int
    truth_to_reference_px: int

    def __post_init__(self) -> None:
        if any(type(x) is not int or not 0 <= x <= _MAX_ERROR for x in (
            self.reference_to_truth_px, self.truth_to_reference_px,
        )):
            raise ValueError('Expected bounded integer reference uncertainty')


@dataclass(frozen=True, slots=True)
class ContactBound:
    status: Literal['bounded', 'unbounded_reference', 'missing_prediction', 'empty_prediction']
    lower_px: int | None = None
    upper_px: int | None = None

    def __post_init__(self) -> None:
        a, b = self.lower_px, self.upper_px
        if self.status == 'bounded':
            if type(a) is not int or type(b) is not int or not 0 <= a <= b <= 2*_MAX_ERROR:
                raise ValueError('Invalid conditional contact bound')
        elif self.status not in ('unbounded_reference', 'missing_prediction', 'empty_prediction') or (
            a is not None or b is not None
        ):
            raise ValueError('Invalid unavailable bound')


def bound_contact_error(error: ContactMaskError, reference: ReferenceError | None) -> ContactBound:
    """Bound H(P,T) using measured directed P/R errors and supplied R/T bounds.

    Truth and reference must describe the same contact set in the same metric.
    No reference bound is estimated here, and no future observation is certified.
    """
    if type(error) is not ContactMaskError or (reference is not None and type(reference) is not ReferenceError):
        raise ValueError('Expected contact comparison and optional reference uncertainty')
    if error.status == 'missing_prediction':
        return ContactBound('missing_prediction')
    if error.status == 'empty_prediction':
        return ContactBound('empty_prediction')
    if reference is None:
        return ContactBound('unbounded_reference')
    a, b = error.prediction_to_reference_px, error.reference_to_prediction_px
    if a is None or b is None:
        raise ValueError('Missing directed distances')
    u, v = reference.reference_to_truth_px, reference.truth_to_reference_px
    return ContactBound('bounded', max(0, a-v, b-u), max(a+u, b+v))


@dataclass(frozen=True, slots=True)
class RadiusProfile:
    """Counts for radii 0..32 inclusive, with all opportunities retained."""

    references: int
    missing: int
    empty: int
    unbounded_reference: int
    within: tuple[int, ...]
    outside: tuple[int, ...]
    indeterminate: tuple[int, ...]


@dataclass(slots=True)
class _ProfileCounts:
    missing: int = 0
    empty: int = 0
    unbounded: int = 0
    bounded: int = 0
    upper_hist: list[int] = field(default_factory=lambda: [0]*_RADII)
    lower_hist: list[int] = field(default_factory=lambda: [0]*_RADII)

    def add(self, bound: ContactBound) -> None:
        if bound.status == 'missing_prediction':
            self.missing += 1
        elif bound.status == 'empty_prediction':
            self.empty += 1
        elif bound.status == 'unbounded_reference':
            self.unbounded += 1
        else:
            lo, hi = bound.lower_px, bound.upper_px
            if lo is None or hi is None:
                raise ValueError('Missing interval')
            self.bounded += 1
            if lo < _RADII:
                self.lower_hist[lo] += 1
            if hi < _RADII:
                self.upper_hist[hi] += 1

    def finish(self) -> RadiusProfile:
        within = tuple(accumulate(self.upper_hist))
        outside = tuple(self.bounded-n for n in accumulate(self.lower_hist))
        unknown = tuple(self.bounded-a-b for a, b in zip(within, outside, strict=True))
        return RadiusProfile(self.bounded+self.missing+self.empty+self.unbounded,
                             self.missing, self.empty, self.unbounded, within, outside, unknown)


def summarize_contact_bounds(
    rows: Iterable[tuple[str, ContactBound]],
) -> tuple[RadiusProfile, dict[str, RadiusProfile]]:
    """One pass, conditional classifications per diagnostic radius and group.

    Each predeclared opportunity must be supplied once, aligned and assigned
    independently to a group by the caller. No negative or unreviewed examples
    are silently scored. Unknown reference error is separate from an interval
    straddling a radius. These counts do not choose an operating radius.
    """
    total = _ProfileCounts()
    groups: dict[str, _ProfileCounts] = {}
    for group, bound in rows:
        if type(group) is not str or not group or type(bound) is not ContactBound:
            raise ValueError('Expected group and conditional bound')
        if group not in groups:
            groups[group] = _ProfileCounts()
        groups[group].add(bound)
        total.add(bound)
    if not groups:
        raise ValueError('Expected at least one reference opportunity')
    return total.finish(), {group: counts.finish() for group, counts in groups.items()}
