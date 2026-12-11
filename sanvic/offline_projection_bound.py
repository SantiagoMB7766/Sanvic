"""Uniform bounds for uncertainty in an externally calibrated projection."""

from fractions import Fraction
from math import isfinite, nextafter


def _numbers(values: tuple, size: int) -> tuple[Fraction, ...]:
    if type(values) is not tuple or len(values) != size:
        raise ValueError('Invalid projection vector')
    try:
        if any(type(v) not in (int, float) or not isfinite(v) for v in values):
            raise ValueError('Invalid projection number')
    except OverflowError as error:
        raise ValueError('Invalid projection number') from error
    return tuple(Fraction(v) for v in values)


def coefficient_error_bound(
    coefficients: tuple[float, ...], absolute_errors: tuple[float, ...],
    domain: tuple[float, float, float, float],
) -> float:
    """Bound the signed metric projection error over a closed pixel domain.

    Both rational maps use the same coefficient normalization. Each true
    coefficient must lie within its externally established absolute error.
    The bound covers those perturbations, not distortion, contact, model
    mismatch or the validity of the supplied uncertainties. No fitting.
    Reject any possible nonpositive denominator; never extrapolate.
    """
    a, b, c, d, e, f = _numbers(coefficients, 6)
    ea, eb, ec, ed, ee, ef = _numbers(absolute_errors, 6)
    x0, y0, x1, y1 = _numbers(domain, 4)
    if not (0 <= x0 < x1 and 0 <= y0 < y1) or min(ea, eb, ec, ed, ee, ef) < 0:
        raise ValueError('Invalid projection domain or uncertainty')
    corners = ((x0, y0), (x0, y1), (x1, y0), (x1, y1))
    denominators = tuple(d*x + e*y + f for x, y in corners)
    # On a nonnegative pixel domain, these are exact uniform bounds for
    # independent absolute errors in the numerator and denominator.
    numerator_error = ea*x1 + eb*y1 + ec
    denominator_error = ed*x1 + ee*y1 + ef
    # The worst perturbed denominator is affine, so its minimum is attained
    # at a corner. This is tighter than subtracting the global error maximum.
    lower = min((d-ed)*x + (e-ee)*y + f-ef for x, y in corners)
    if lower <= 0:
        raise ValueError('Possible nonpositive projection denominator')
    magnitude = max(abs((a*x+b*y+c)/q) for (x, y), q in zip(corners, denominators, strict=True))
    bound = (numerator_error + magnitude*denominator_error)/lower
    try:
        result = float(bound)
        if Fraction(result) < bound:
            result = nextafter(result, float('inf'))
    except (OverflowError, ValueError) as error:
        raise ValueError('Unrepresentable projection error bound') from error
    if not isfinite(result):
        raise ValueError('Unrepresentable projection error bound')
    return result
