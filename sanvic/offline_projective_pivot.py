"""Conditional image-space exclusion of a stationary interior axial pivot."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction


Interval = tuple[float, float]


def _number(value: float) -> Fraction:
    if type(value) not in (int, float) or not -1e9 <= value <= 1e9:
        raise ValueError("Invalid image coordinate or margin")
    return Fraction(value)


def _interval(value: Interval) -> tuple[Fraction, Fraction]:
    if type(value) is not tuple or len(value) != 2:
        raise ValueError("Expected a closed interval")
    lo, hi = map(_number, value)
    if lo > hi:
        raise ValueError("Reversed interval")
    return lo, hi


@dataclass(frozen=True, slots=True)
class AxisImageSupport:
    index: int
    base_px: Interval | None
    cap_px: Interval | None
    extra_px: float = 0.0


@dataclass(frozen=True, slots=True)
class ProjectivePivotGap:
    max_lower_px: Fraction
    min_upper_px: Fraction
    lower_index: int
    upper_index: int

    @property
    def gap_px(self) -> Fraction:
        """Strictly positive only when the common projection is impossible."""
        return max(Fraction(0), self.max_lower_px - self.min_upper_px)


def fixed_axis_pivot_gap(
    frames: Iterable[AxisImageSupport],
) -> ProjectivePivotGap | None:
    """Intersect outer axis projection hulls in one common image coordinate.

    Endpoints enclose projections of the SAME material axis segment, with
    positive depth in a central camera. A segment projects between its
    projected endpoints, by positive depth-weighted convex combination.
    Supply external extra_px bounds covering endpoint error, distortion
    and any change from a common reference projection over the entire axis.
    Do not substitute static-mark residuals for such bounds.

    A fixed point within the segment would project to a common coordinate
    in the reference image. A strictly positive gap rules this out under
    the supplied assumptions; zero is inconclusive, including tangency.
    Unknown endpoints or fewer than two frames yield None. Gaps in index
    order are allowed: this is an endpoint test, not temporal continuity.
    Ties preserve the earliest witness. O(n) comparisons, constant number
    of retained rationals; exact for supplied finite binary numbers.
    No identity, camera, contact, physical crossing or external pivot proof.
    """
    previous = -1
    count = 0
    missing = False
    left = right = None
    li = ri = -1
    for frame in frames:
        if (type(frame) is not AxisImageSupport or type(frame.index) is not int
                or not previous < frame.index <= (1 << 63)-1):
            raise ValueError("Invalid or unordered frame index")
        previous = frame.index
        count += 1
        margin = _number(frame.extra_px)
        if margin < 0:
            raise ValueError("Negative margin")
        base = None if frame.base_px is None else _interval(frame.base_px)
        cap = None if frame.cap_px is None else _interval(frame.cap_px)
        if base is None or cap is None:
            missing = True
            continue
        lo = min(base[0], cap[0]) - margin
        hi = max(base[1], cap[1]) + margin
        if left is None or lo > left:
            left, li = lo, frame.index
        if right is None or hi < right:
            right, ri = hi, frame.index
    if count < 2 or missing or left is None or right is None:
        return None
    return ProjectivePivotGap(left, right, li, ri)
