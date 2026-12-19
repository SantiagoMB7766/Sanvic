"""Conditional image-space exclusion of a stationary interior axial pivot."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor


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


Rect = tuple[float, float, float, float]
_Point = tuple[Fraction, Fraction]


@dataclass(frozen=True, slots=True)
class AxisImageSupport2D:
    index: int
    base_px: Rect | None
    cap_px: Rect | None
    extra_px: float = 0.0


@dataclass(frozen=True, slots=True)
class ProjectivePivotSeparation2D:
    first_index: int
    last_index: int
    normal: _Point
    first_upper_px: Fraction
    last_lower_px: Fraction

    @property
    def gap_px(self) -> Fraction:
        """Gap along the L1-normalized separating direction, not Euclidean distance."""
        return max(Fraction(0), self.last_lower_px - self.first_upper_px)


def _corners(rect: Rect, margin: Fraction) -> list[_Point]:
    if type(rect) is not tuple or len(rect) != 4:
        raise ValueError("Expected a closed rectangle (x0, y0, x1, y1)")
    x0, y0, x1, y1 = map(_number, rect)
    if x0 > x1 or y0 > y1:
        raise ValueError("Reversed rectangle")
    return [(x, y) for x in (x0-margin, x1+margin) for y in (y0-margin, y1+margin)]


def clockwise_display_support(
    row: AxisImageSupport2D, *, native_size: tuple[int, int], display_size: tuple[int, int],
) -> AxisImageSupport2D:
    """Rotate clockwise then scale the full image using pixel-centre coordinates.

    Sizes are (width, height). Expand native L-infinity uncertainty before
    anisotropic scaling. Round each final bound outwards exactly once. Never
    clip a bound to the visible frame. Crops, padding, resampling footprints
    and camera uncertainty need their own evidence outside this conversion.
    """
    for size in (native_size, display_size):
        if (type(size) is not tuple or len(size) != 2
                or any(type(n) is not int or not 1 <= n <= 10**9 for n in size)):
            raise ValueError("Invalid image size")
    margin = _frame_margin(row)
    width, height = native_size
    sx, sy = Fraction(display_size[0], height), Fraction(display_size[1], width)
    half = Fraction(1, 2)

    def convert(rect: Rect | None) -> Rect | None:
        if rect is None:
            return None
        corners = _corners(rect, margin)
        (x0, y0), (x1, y1) = corners[0], corners[-1]
        result = (floor((height - half - y1) * sx - half),
                  floor((x0 + half) * sy - half),
                  ceil((height - half - y0) * sx - half),
                  ceil((x1 + half) * sy - half))
        if any(abs(v) > 10**9 for v in result):
            raise ValueError("Transformed support exceeds coordinate budget")
        return result

    return AxisImageSupport2D(row.index, convert(row.base_px), convert(row.cap_px))


def _turn(a: _Point, b: _Point, c: _Point) -> Fraction:
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def _hull(points: list[_Point]) -> list[_Point]:
    ordered = sorted(set(points))
    if len(ordered) <= 1:
        return ordered
    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and _turn(out[-2], out[-1], p) <= 0:
                out.pop()
            out.append(p)
        return out
    return half(ordered)[:-1] + half(reversed(ordered))[:-1]


def _frame_margin(row: AxisImageSupport2D) -> Fraction:
    if (type(row) is not AxisImageSupport2D or type(row.index) is not int
            or not 0 <= row.index <= (1 << 63)-1):
        raise ValueError("Invalid frame")
    margin = _number(row.extra_px)
    if margin < 0:
        raise ValueError("Negative margin")
    return margin


def _axis_hull(row: AxisImageSupport2D) -> list[_Point] | None:
    margin = _frame_margin(row)
    base = None if row.base_px is None else _corners(row.base_px, margin)
    cap = None if row.cap_px is None else _corners(row.cap_px, margin)
    return None if base is None or cap is None else _hull(base + cap)


def fixed_axis_pivot_separation_2d(
    first: AxisImageSupport2D, last: AxisImageSupport2D,
) -> ProjectivePivotSeparation2D | None:
    """Conditional two-frame outer-hull test in a common reference image.

    Rectangles enclose the projections of the same axis endpoints. Extra
    error bounds apply in L-infinity to the entire projected segment,
    including distortion and reference-camera variation. Convexity of
    positive-depth perspective and the separating axis theorem then
    exclude a common projected point if gap_px > 0. Zero (also tangency)
    is inconclusive; missing endpoints return None. No crossing, contact,
    identity, calibration, continuity or external-pivot certification.
    Fixed-size inputs: at most eight corners per hull; exact rationals.
    """
    a, b = _axis_hull(first), _axis_hull(last)
    if first.index >= last.index:
        raise ValueError("Invalid frame order")
    if a is None or b is None:
        return None
    axes = [(Fraction(1), Fraction(0)), (Fraction(0), Fraction(1))]
    for hull in (a, b):
        for p, q in zip(hull, hull[1:] + hull[:1]):
            dx, dy = q[0]-p[0], q[1]-p[1]
            norm = abs(dx) + abs(dy)
            if norm:
                axes.append((-dy/norm, dx/norm))
    best = None
    seen = set()
    for nx, ny in axes:
        # Both directions are evaluated below. Preserve the first witness on ties.
        if (nx, ny) in seen or (-nx, -ny) in seen:
            continue
        seen.add((nx, ny))
        pa = [nx*x + ny*y for x, y in a]
        pb = [nx*x + ny*y for x, y in b]
        for direction, upper, lower in (
            ((nx, ny), max(pa), min(pb)),
            ((-nx, -ny), -min(pa), -max(pb)),
        ):
            if best is None or lower-upper > best.last_lower_px-best.first_upper_px:
                best = ProjectivePivotSeparation2D(first.index, last.index, direction, upper, lower)
    return best
