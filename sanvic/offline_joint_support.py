"""Outer transverse pose bounds for offline material-point hypotheses."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from .offline_chain_brackets import ChainSample

Interval = tuple[float, float]
Bounds = tuple[Fraction, Fraction]


def _checked(x: float) -> float:
    if type(x) not in (int, float) or not -1e9 <= x <= 1e9:
        raise ValueError("Invalid metric input")
    return x


def _scalar(x: float) -> Fraction:
    return Fraction(_checked(x))


def _checked_pair(pair: Interval) -> Interval:
    if type(pair) is not tuple or len(pair) != 2:
        raise ValueError("Expected two bounds")
    a, b = _checked(pair[0]), _checked(pair[1])
    if a > b:
        raise ValueError("Reversed bounds")
    return a, b


def _bounds(pair: Interval) -> Bounds:
    a, b = _checked_pair(pair)
    return Fraction(a), Fraction(b)


@dataclass(frozen=True, slots=True)
class PoseSupport:
    axis_dx_mm: Bounds
    pivot_x_mm: Bounds


def pose_support(
    anchor_mm: Interval,
    rim_mm: Interval,
    *,
    length_mm: float,
    radius_mm: float,
    pivot_mm: float,
    label_axial_mm: Interval,
    silhouette_mm: Interval | None = None,
    max_axis_dx_mm: float | None = None,
) -> PoseSupport | None:
    """Project a relaxed cylinder onto axis displacement and one axial pivot.

    All inputs share a transverse world coordinate. The rim is one visible
    basal point, not necessarily the same point across frames. The optional
    full silhouette must enclose both axis endpoints in world coordinates.
    Radius bounds BOTH material offsets. Intervals include upstream errors.

    With base b and top b+d, label axis b+t*d lies within radius of
    the observed label for some admissible t. Split by sign of d. Each
    constraint becomes an affine lower or upper bound on b. Linear extrema
    occur at line intersections or strip endpoints. Exact for this relaxation
    of supplied binary numbers. Dropping radial coupling and shared t across
    frames widens the hull. Nonempty does not establish a realizable pose.
    """
    length, radius, pivot = map(_scalar, (length_mm, radius_mm, pivot_mm))
    low, high = _bounds(label_axial_mm)
    cap = length if max_axis_dx_mm is None else _scalar(max_axis_dx_mm)
    if not (
        length > 0
        and radius >= 0
        and 0 <= pivot <= length
        and 0 <= low <= high <= length
        and 0 <= cap <= length
    ):
        raise ValueError("Invalid cylinder domain")
    a, z = _bounds(anchor_mm)
    b, y = _bounds(rim_mm)
    zero, one = Fraction(0), Fraction(1)
    lower = [(b - radius, zero)]
    upper = [(y + radius, zero)]
    if silhouette_mm is not None:
        left, right = _bounds(silhouette_mm)
        lower.extend(((left, zero), (left, -one)))
        upper.extend(((right, zero), (right, -one)))
    vertices = []
    for start, stop, near, far in ((-cap, zero, high, low), (zero, cap, low, high)):
        floors = [*lower, (a - radius, -far / length)]
        ceilings = [*upper, (z + radius, -near / length)]
        offsets = {start, stop}
        for (u, m), (v, n) in combinations(floors + ceilings, 2):
            if m != n:
                d = (v - u) / (m - n)
                if start <= d <= stop:
                    offsets.add(d)
        for d in offsets:
            lo = max(u + m * d for u, m in floors)
            hi = min(u + m * d for u, m in ceilings)
            if lo <= hi:
                shift = d * pivot / length
                vertices.append((d, lo + shift, hi + shift))
    if not vertices:
        return None
    dx, lows, highs = zip(*vertices)
    return PoseSupport((min(dx), max(dx)), (min(lows), max(highs)))


def motion_floor(
    first: PoseSupport | None, last: PoseSupport | None
) -> Fraction | None:
    """Minimum unsigned pivot displacement implied by two projected hulls."""
    if first is None or last is None:
        return None
    a, b = first.pivot_x_mm
    c, d = last.pivot_x_mm
    return max(Fraction(0), c - b, a - d)


def spin_floor(
    samples: Iterable[ChainSample],
    *,
    radius_mm: float,
    uncertainty_mm: float,
    max_gap_ns: int,
) -> Fraction | None:
    """Minimum axis excursion for spin around a vertical axis, not arbitrary tilt.

    Call once per linked hypothesis. Encode ambiguity, camera movement outside
    the calibration domain or occlusion as missing coordinates. Reject the
    entire run on discontinuity. A positive value excludes stationary yaw only.
    """
    radius, error = _scalar(radius_mm), _scalar(uncertainty_mm)
    if min(radius, error) < 0 or type(max_gap_ns) is not int or max_gap_ns <= 0:
        raise ValueError("Invalid run parameters")
    extremes = _run_extremes(samples, max_gap_ns)
    if extremes is None:
        return None
    left, right = extremes
    return max(Fraction(0), left - right - 2 * (radius + error))


def _run_extremes(samples: Iterable[ChainSample], max_gap_ns: int) -> Bounds | None:
    # Ordering finite Python ints/floats is exact. Convert only the two
    # surviving values before any arithmetic, even on very long tracks.
    previous = None
    count = 0
    left, right = -1e9, 1e9
    for row in samples:
        if (
            type(row) is not ChainSample
            or type(row.index) is not int
            or type(row.timestamp_ns) is not int
            or min(row.index, row.timestamp_ns) < 0
        ):
            raise ValueError("Invalid run sample")
        if row.coordinate_mm is None or (
            previous is not None
            and (
                row.index != previous.index + 1
                or not 0 < row.timestamp_ns - previous.timestamp_ns <= max_gap_ns
            )
        ):
            return None
        lo, hi = _checked_pair(row.coordinate_mm)
        left, right = max(left, lo), min(right, hi)
        previous = row
        count += 1
    if count < 2:
        return None
    return Fraction(left), Fraction(right)


def pivot_excluded(
    samples: Iterable[ChainSample],
    *,
    length_mm: float,
    radius_mm: float,
    pivot_mm: float,
    label_axial_mm: Interval,
    max_gap_ns: int,
    rim_by_index: dict[int, Interval],
) -> bool | None:
    """Test a fixed axial pivot under arbitrary rotation in a common frame.

    Supply a continuous linked run with upstream errors included. A sparse
    rim is optional geometric evidence, never a substitute for a missing
    material link. Use None coordinates for ambiguous links. Only rim
    entries within the run are used. True excludes a stationary pivot under
    these assumptions, False is inconclusive, None signals a broken run or
    an inconsistent single-frame model. No physical event is inferred.
    """
    length, radius, pivot = map(_scalar, (length_mm, radius_mm, pivot_mm))
    low, high = _bounds(label_axial_mm)
    if not (
        length > 0
        and radius >= 0
        and 0 <= pivot <= length
        and 0 <= low <= high <= length
        and type(max_gap_ns) is int
        and max_gap_ns > 0
    ):
        raise ValueError("Invalid pivot domain")
    # Any label point lies in a ball about the pivot. Its transverse
    # projection must also intersect every available pose hull.
    reach2 = max((low - pivot) ** 2, (high - pivot) ** 2) + radius**2
    hull: Bounds | None = None
    inconsistent = False

    def observed() -> Iterable[ChainSample]:
        nonlocal hull, inconsistent
        for row in samples:
            yield row  # _run_extremes validates the row before resumption.
            if row.index not in rim_by_index or row.coordinate_mm is None:
                continue
            support = pose_support(
                row.coordinate_mm,
                rim_by_index[row.index],
                length_mm=length_mm,
                radius_mm=radius_mm,
                pivot_mm=pivot_mm,
                label_axial_mm=label_axial_mm,
            )
            if support is None:
                inconsistent = True
                return
            a, b = support.pivot_x_mm
            hull = (a, b) if hull is None else (max(a, hull[0]), min(b, hull[1]))

    extremes = _run_extremes(observed(), max_gap_ns)
    if inconsistent or extremes is None:
        return None
    left, right = extremes
    if left > right and (left - right) ** 2 > 4 * reach2:
        return True
    if hull is None:
        return False
    lo, hi = hull
    return lo > hi or max(Fraction(0), left - hi, lo - right) ** 2 > reach2
