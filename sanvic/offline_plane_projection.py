"""Conservative metric projection of externally established plane extrema."""

from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, nextafter

from .offline_physical_decision import FootprintEnvelope


Rect = tuple[float, float, float, float]


def _ratio(value: float) -> Fraction:
    if type(value) not in (int, float):
        raise ValueError('Invalid projection number')
    try:
        finite = isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError('Invalid projection number')
    return Fraction(value)


def _rect(rect: Rect) -> tuple[Fraction, ...]:
    if type(rect) is not tuple or len(rect) != 4:
        raise ValueError('Invalid plane rectangle')
    x0, y0, x1, y1 = map(_ratio, rect)
    if not 0 <= x0 <= x1 or not 0 <= y0 <= y1:
        raise ValueError('Invalid plane rectangle')
    return x0, y0, x1, y1


def _corners(rect: tuple[Fraction, ...]):
    x0, y0, x1, y1 = rect
    return ((x0, y0), (x0, y1), (x1, y0), (x1, y1))


def _outward(value: Fraction, *, lower: bool) -> float:
    result = float(value)
    if (lower and Fraction(result) > value) or (not lower and Fraction(result) < value):
        result = nextafter(result, -float('inf') if lower else float('inf'))
    if not isfinite(result):
        raise ValueError('Unrepresentable metric bound')
    return result


@dataclass(frozen=True, slots=True)
class PlaneProjection:
    """Signed metric distance (a*x+b*y+c)/(d*x+e*y+f), in millimetres.

    Parameters and a uniform absolute error bound must come from an external
    calibrated plane and remain valid throughout the declared pixel domain.
    No fitting, certification, silhouette mapping, or statistical calibration.
    The denominator must be positive everywhere in the closed domain.
    """

    coefficients: tuple[float, float, float, float, float, float]
    domain: Rect
    error_mm: float
    _coeff: tuple[Fraction, ...] = field(init=False, repr=False)
    _domain: tuple[Fraction, ...] = field(init=False, repr=False)
    _error: Fraction = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.coefficients) is not tuple or len(self.coefficients) != 6:
            raise ValueError('Invalid projection coefficients')
        coeff = tuple(map(_ratio, self.coefficients))
        domain = _rect(self.domain)
        error = _ratio(self.error_mm)
        if error < 0 or domain[0] == domain[2] or domain[1] == domain[3]:
            raise ValueError('Invalid projection domain or error')
        d, e, f = coeff[3:]
        if any(d*x + e*y + f <= 0 for x, y in _corners(domain)):
            raise ValueError('Projection pole or nonpositive denominator')
        object.__setattr__(self, '_coeff', coeff)
        object.__setattr__(self, '_domain', domain)
        object.__setattr__(self, '_error', error)

    def project_interval(self, rect: Rect) -> tuple[float, float] | None:
        """Exact corner extrema for a linear-fractional function, then widen.

        Return None outside the calibrated domain; no extrapolation/clipping.
        Rational operations interpret stored binary floats exactly. Outward
        conversion and the external error bound preserve interval containment.
        """
        x0, y0, x1, y1 = region = _rect(rect)
        u0, v0, u1, v1 = self._domain
        if not (u0 <= x0 <= x1 <= u1 and v0 <= y0 <= y1 <= v1):
            return None
        a, b, c, d, e, f = self._coeff
        values = tuple((a*x+b*y+c)/(d*x+e*y+f) for x, y in _corners(region))
        try:
            return (_outward(min(values)-self._error, lower=True),
                    _outward(max(values)+self._error, lower=False))
        except (OverflowError, ValueError):
            return None

    def footprint_from_extrema(self, lower: Rect, upper: Rect) -> FootprintEnvelope | None:
        """Map independently localized physical min/max extrema, not a box.

        Each region must contain the corresponding actual extremum on the
        support plane. This function does not verify that evidence. If their
        signed order is not guaranteed, abstain instead of swapping endpoints.
        """
        lo = self.project_interval(lower)
        hi = self.project_interval(upper)
        if lo is None or hi is None or lo[1] > hi[0]:
            return None
        return FootprintEnvelope(lo[0], lo[1], hi[0], hi[1])
