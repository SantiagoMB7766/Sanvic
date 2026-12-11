"""Conditional metric calibration from externally bounded strip anchors."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, nextafter

from .offline_projection_bound import coefficient_error_bound


@dataclass(frozen=True, slots=True)
class StripCalibration:
    """Parameters for PlaneProjection; not an attestation of physical truth."""

    coefficients: tuple[float, ...]
    coefficient_errors: tuple[float, ...]
    domain: tuple[float, float, float, float]
    coefficient_error_mm: float
    error_mm: float


def _values(values: tuple, size: int) -> tuple[Fraction, ...]:
    if type(values) is not tuple or len(values) != size:
        raise ValueError('Invalid calibration vector')
    try:
        if any(type(v) not in (int, float) or not isfinite(v) for v in values):
            raise ValueError('Invalid calibration number')
    except OverflowError as error:
        raise ValueError('Invalid calibration number') from error
    return tuple(Fraction(v) for v in values)


def _inverse(matrix: list[list[Fraction]]) -> list[list[Fraction]]:
    n = len(matrix)
    rows = [row + [Fraction(i == j) for j in range(n)] for i, row in enumerate(matrix)]
    for i in range(n):
        pivot = next((j for j in range(i, n) if rows[j][i]), None)
        if pivot is None:
            raise ValueError('Singular strip calibration')
        rows[i], rows[pivot] = rows[pivot], rows[i]
        v = rows[i][i]
        rows[i] = [x/v for x in rows[i]]
        for j in range(n):
            if i != j and (v := rows[j][i]):
                rows[j] = [x-v*y for x, y in zip(rows[j], rows[i], strict=True)]
    return [row[n:] for row in rows]


def _dot(a, b):
    return sum((x*y for x, y in zip(a, b, strict=True)), Fraction(0))


def _up(value: Fraction) -> float:
    try:
        result = float(value)
        if Fraction(result) < value:
            result = nextafter(result, float('inf'))
    except (OverflowError, ValueError) as error:
        raise ValueError('Unrepresentable calibration bound') from error
    if not isfinite(result):
        raise ValueError('Unrepresentable calibration bound')
    return result


def calibrate_strip(
    corners: tuple[tuple[float, float], ...],
    corner_errors: tuple[tuple[float, float], ...],
    width_mm: float, width_error_mm: float,
    domain: tuple[float, float, float, float], *, other_error_mm: float,
) -> StripCalibration:
    """Propagate externally justified absolute anchor/width error bounds.

    Ordered left/top, right/top, right/bottom, left/bottom correspondences
    on two coplanar parallel pairs. Both maps use h33=1; longitudinal
    coordinate is an arbitrary unit. Pixel errors bound each coordinate,
    width is perpendicular strip width. Other physical model errors must
    be separately justified as a uniform metric bound; no inference from
    fit residuals or certification of these assumptions is performed.
    Reject when the sufficient inverse perturbation or pole test fails.
    """
    if (type(corners) is not tuple or len(corners) != 4
            or type(corner_errors) is not tuple or len(corner_errors) != 4):
        raise ValueError('Expected four ordered anchors and their errors')
    points = tuple(_values(p, 2) for p in corners)
    errors = tuple(_values(p, 2) for p in corner_errors)
    width, ew, other = _values((width_mm, width_error_mm, other_error_mm), 3)
    x0, y0, x1, y1 = _values(domain, 4)
    if not (0 <= x0 < x1 <= 1_000_000 and 0 <= y0 < y1 <= 1_000_000
            and 0 <= ew < width <= 1_000_000 and other >= 0):
        raise ValueError('Invalid calibration domain or width uncertainty')
    for (x, y), (ex, ey) in zip(points, errors, strict=True):
        if not (ex >= 0 and ey >= 0 and x0 <= x-ex <= x+ex <= x1
                and y0 <= y-ey <= y+ey <= y1):
            raise ValueError('Anchor uncertainty outside domain')
    turns = []
    for i in range(4):
        x, y = points[i]
        a, b = points[(i+1) % 4]
        c, d = points[(i+2) % 4]
        turns.append((a-x)*(d-b)-(b-y)*(c-a))
    if not (all(t > 0 for t in turns) or all(t < 0 for t in turns)):
        raise ValueError('Anchors must form an ordered convex quadrilateral')
    zero, one = Fraction(0), Fraction(1)
    # Fit dimensionless strip coordinates in normalized pixel coordinates.
    # Width only scales the transverse numerator, not the denominator.
    half = one/2
    targets = ((-half, zero), (half, zero), (half, one), (-half, one))
    matrix, uncertainty, rhs = [], [], []
    for (x, y), (ex, ey), (s, t) in zip(points, errors, targets, strict=True):
        x, y, ex, ey = x/x1, y/y1, ex/x1, ey/y1
        matrix.extend(([x, y, one, zero, zero, zero, -s*x, -s*y],
                       [zero, zero, zero, x, y, one, -t*x, -t*y]))
        uncertainty.extend(([ex, ey, zero, zero, zero, zero, abs(s)*ex, abs(s)*ey],
                            [zero, zero, zero, ex, ey, zero, abs(t)*ex, abs(t)*ey]))
        rhs.extend((s, t))
    inverse = _inverse(matrix)
    nominal = [_dot(row, rhs) for row in inverse]
    absolute_inverse = [[abs(v) for v in row] for row in inverse]
    row_sums = [sum(row, zero) for row in uncertainty]
    # |A^-1| E is nonnegative: its infinity norm is the largest row sum.
    rho_rows = [_dot(row, row_sums) for row in absolute_inverse]
    rho = max(rho_rows)
    if rho >= 1:
        raise ValueError('Anchor uncertainty cannot certify invertibility')
    abs_nominal = [abs(v) for v in nominal]
    forcing = [_dot(row, abs_nominal) for row in uncertainty]
    z = [_dot(row, forcing) for row in absolute_inverse]
    radius = max(z)/(1-rho)
    bounds = [v+r*radius for v, r in zip(z, rho_rows, strict=True)]
    # Convert normalized coefficients back to pixel/mm units. Include
    # the cross term from the independent uncertainty in physical width.
    indices = (0, 1, 2, 6, 7)
    divisors = (x1, y1, one, x1, y1)
    exact, exact_errors = [], []
    for i, divisor in zip(indices, divisors, strict=True):
        value, bound = nominal[i], bounds[i]
        if i < 3:
            bound = width*bound + ew*(abs(value)+bound)
            value *= width
        exact.append(value/divisor)
        exact_errors.append(bound/divisor)
    exact.append(one)
    exact_errors.append(zero)
    try:
        coeff = tuple(float(v) for v in exact)
    except OverflowError as error:
        raise ValueError('Unrepresentable calibration coefficients') from error
    if not all(isfinite(v) for v in coeff):
        raise ValueError('Unrepresentable calibration coefficients')
    # Include conversion from exact fit to binary64 in the uncertainty box.
    error = tuple(_up(u+abs(q-Fraction(v)))
                  for u, q, v in zip(exact_errors, exact, coeff, strict=True))
    coefficient_mm = coefficient_error_bound(coeff, error, domain)
    total = _up(Fraction(coefficient_mm)+other)
    return StripCalibration(coeff, error, domain, coefficient_mm, total)
