"""Offline enclosure of coefficient-box projection error, not calibration."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, nextafter

from .offline_projection_bound import _numbers


@dataclass(frozen=True, slots=True)
class ProjectionErrorCertificate:
    """Bounds on the worst error over the declared independent coefficient box."""

    lower_mm: float
    upper_mm: float
    cells: int
    depth: int


def _outward(value: Fraction, *, upper: bool) -> float:
    try:
        result = float(value)
        represented = Fraction(result)
        if upper and represented < value:
            result = nextafter(result, float('inf'))
        elif not upper and represented > value:
            result = nextafter(result, 0.)
    except (OverflowError, ValueError) as error:
        raise ValueError('Unrepresentable projection error certificate') from error
    if not isfinite(result):
        raise ValueError('Unrepresentable projection error certificate')
    return result


def coefficient_error_certificate(
    coefficients: tuple[float, ...], absolute_errors: tuple[float, ...],
    domain: tuple[float, float, float, float], *, depth: int = 2,
) -> ProjectionErrorCertificate:
    """Enclose the supremum using a bounded dyadic grid and exact rationals.

    The numerator and denominator coefficient errors are independent absolute
    bounds under a fixed normalization. The pointwise worst error is
    (En + abs(N/Q)*Eq)/(Q-Eq), where En and Eq are affine and nonnegative.
    Each cell uses its corners for the nominal ratio extrema and minimum
    perturbed denominator; maxima of En/Eq occur at its upper-right corner.
    The corner witnesses lower-bound the supremum over the declared box.
    They do not measure error in the actual camera. Unknown distortion,
    contact, continuity and uncertain input error bounds remain external.
    Depth 0 equals the original uniform upper bound; depth <= 4 caps the
    grid at 256 cells / 289 unique vertices. No runtime or default changes.
    """
    if type(depth) is not int or not 0 <= depth <= 4:
        raise ValueError('Invalid certificate refinement depth')
    a, b, c, d, e, f = _numbers(coefficients, 6)
    ea, eb, ec, ed, ee, ef = _numbers(absolute_errors, 6)
    x0, y0, x1, y1 = _numbers(domain, 4)
    if not (0 <= x0 < x1 and 0 <= y0 < y1) or min(ea, eb, ec, ed, ee, ef) < 0:
        raise ValueError('Invalid projection domain or uncertainty')
    corners = ((x0, y0), (x0, y1), (x1, y0), (x1, y1))
    if min((d-ed)*x + (e-ee)*y + f-ef for x, y in corners) <= 0:
        raise ValueError('Possible nonpositive projection denominator')

    n = 1 << depth
    dx, dy = (x1-x0)/n, (y1-y0)/n
    lower = Fraction(0)
    upper = Fraction(0)
    previous = []
    # Retain two rows, not the complete grid. Each shared vertex is evaluated once.
    for i in range(n+1):
        x = x0+i*dx
        current = []
        for j in range(n+1):
            y = y0+j*dy
            q = d*x+e*y+f
            en, eq = ea*x+eb*y+ec, ed*x+ee*y+ef
            magnitude = abs((a*x+b*y+c)/q)
            denominator = q-eq
            lower = max(lower, (en+magnitude*eq)/denominator)
            current.append((magnitude, denominator))
            if i and j:
                vertices = (previous[j-1], previous[j], current[j-1], current[j])
                cell = (en+max(v[0] for v in vertices)*eq)/min(v[1] for v in vertices)
                upper = max(upper, cell)
        previous = current
    return ProjectionErrorCertificate(_outward(lower, upper=False),
                                      _outward(upper, upper=True), n*n, depth)
