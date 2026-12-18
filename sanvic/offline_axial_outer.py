"""Exact rational outer axial cells for supplied geometric error bounds."""

from fractions import Fraction
from math import isqrt

Vec3 = tuple[float, float, float]
Bounds = tuple[Fraction, Fraction]


def _scalar(x: float) -> Fraction:
    if type(x) not in (int, float) or not -1e9 <= x <= 1e9:
        raise ValueError("Invalid finite scalar")
    return Fraction(x)


def _vector(v: Vec3) -> tuple[Fraction, ...]:
    if type(v) is not tuple or len(v) != 3:
        raise ValueError("Expected three-vector")
    return tuple(map(_scalar, v))


def _dot(a: tuple[Fraction, ...], b: tuple[Fraction, ...]) -> Fraction:
    return sum((x*y for x, y in zip(a, b)), Fraction(0))


def _ceil_sqrt(x: Fraction) -> int:
    n = isqrt(x.numerator // x.denominator)
    return n + (n*n < x)


def _cells(a: Fraction, b: Fraction, c: Fraction, length: Fraction,
           cells: int) -> Bounds | None:
    """Hull of every closed uniform cell intersecting a*p*p+b*p+c <= 0."""
    step = length / cells
    vertex = -b/(2*a) if a > 0 else None

    def value(p: Fraction) -> Fraction:
        return (a*p+b)*p+c

    def hit(lo: Fraction, hi: Fraction) -> bool:
        if vertex is not None and lo <= vertex <= hi:
            return value(vertex) <= 0
        return min(value(lo), value(hi)) <= 0

    zero = Fraction(0)
    if not hit(zero, length):
        return None
    # Prefix/suffix existence is monotone even for a disconnected set.
    lo, hi = 0, cells-1
    while lo < hi:
        mid = (lo+hi)//2
        if hit(zero, (mid+1)*step):
            hi = mid
        else:
            lo = mid+1
    first = lo
    lo, hi = first, cells-1
    while lo < hi:
        mid = (lo+hi+1)//2
        if hit(mid*step, length):
            lo = mid
        else:
            hi = mid-1
    return first*step, (lo+1)*step


def axial_outer_cells(
    center_mm: Vec3, axis: Vec3, ray: Vec3, *, length_mm: float,
    radius_mm: float, center_error_mm: float, axis_chord_error: float,
    ray_sine_error: float, cells: int = 255,
) -> tuple[Bounds | None, Bounds | None]:
    """Conservative axial hull per sign, on closed cells of [0, length].

    True base C must lie within center_error_mm of center_mm. For a signed
    unit axis N, ||N - (+/-axis)|| <= axis_chord_error. For the actual
    material point Q and nonzero nominal ray r, the sine of the angle
    between Q and the line through r must be <= ray_sine_error. Its
    perpendicular material displacement from C+p*N is <= radius_mm.
    Bounds must be supplied externally; none are estimated here.

    ||Q|| <= ceil(||center_mm||)+center_error_mm+p+radius_mm.
    Projection onto r's normal plane and the triangle inequality give
    distance(center_mm+p*(+/-axis), line(r)) <= B + A*p, where
    B=radius+center_error+ray_sine_error*(ceil(||center||)+center_error+radius)
    and A=axis_chord_error+ray_sine_error. Both sides are nonnegative.
    Squaring and multiplying by r.r produces a rational quadratic.

    The returned hull is exact for cells intersecting that relaxation,
    with binary input numbers treated as exact. It includes all feasible
    p under the stated bounds, but may be wider than physical support or
    nominal cylinder intersection even at zero errors. None means empty
    relaxation for that sign only. No association, calibration, continuity
    or physical flags; missing observations belong to the caller.
    """
    c, n, r = map(_vector, (center_mm, axis, ray))
    length, radius, ec, en, er = map(_scalar, (length_mm, radius_mm,
        center_error_mm, axis_chord_error, ray_sine_error))
    rr, nn, cc = _dot(r, r), _dot(n, n), _dot(c, c)
    if not (length > 0 and radius >= 0 and ec >= 0 and 0 <= en <= 2
            and 0 <= er <= 1 and rr > 0 and 0 < nn <= 9
            and type(cells) is int and 1 <= cells <= 1_000_000):
        raise ValueError("Invalid axial domain")
    cr, nr = _dot(c, r), _dot(n, r)
    B = radius+ec+er*(_ceil_sqrt(cc)+ec+radius)
    A = en+er
    q2 = rr*(nn-A*A)-nr*nr
    q0 = rr*(cc-B*B)-cr*cr
    cross = rr*_dot(c, n)-cr*nr
    return (_cells(q2, 2*(cross-rr*A*B), q0, length, cells),
            _cells(q2, 2*(-cross-rr*A*B), q0, length, cells))
