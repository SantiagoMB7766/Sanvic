"""Necessary projective consistency checks for nominal collinear floor marks."""

from fractions import Fraction
from itertools import product
from math import isfinite


Interval = tuple[Fraction, Fraction]


def _number(value: int | float | Fraction) -> Fraction:
    if type(value) not in (int, float, Fraction):
        raise ValueError('Invalid grid coordinate or error')
    if type(value) is float and not isfinite(value):
        raise ValueError('Invalid grid coordinate or error')
    result = Fraction(value)
    if abs(result) > 1_000_000:
        raise ValueError('Grid coordinate or error outside lab domain')
    return result


def _error(value: int | float | Fraction) -> Fraction:
    radius = _number(value)
    if radius < 0:
        raise ValueError('Negative localization error')
    return radius


def oriented_area_interval(
    points: tuple[tuple[int | float | Fraction, int | float | Fraction], ...],
    error_px: int | float | Fraction,
) -> Interval:
    """Exact bounds on twice the signed area of three uncertain image points.

    Each of the six coordinates has independent absolute error <= error_px.
    The determinant is separately affine in all six coordinates, so its
    extrema are attained at the 64 corners. Excluding zero rules out
    collinearity under this model. Including zero is not a joint grid fit.
    """
    radius = _error(error_px)
    if (type(points) is not tuple or len(points) != 3
            or any(type(p) is not tuple or len(p) != 2 for p in points)):
        raise ValueError('Expected three image points')
    coordinates = tuple(_number(v) for p in points for v in p)
    boxes = tuple((v-radius, v+radius) for v in coordinates)
    areas = tuple((bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
                  for ax, ay, bx, by, cx, cy in product(*boxes))
    return min(areas), max(areas)


def _ratio(a: Fraction, b: Fraction, c: Fraction, d: Fraction) -> Fraction:
    return (c-a)*(d-b)/((d-a)*(c-b))


def cross_ratio_interval(
    coordinates: tuple[int | float | Fraction, ...],
    error_px: int | float | Fraction,
) -> Interval | None:
    """Exact cross-ratio range for four ordered scalar image coordinates.

    Four equally spaced collinear marks have cross-ratio 4/3 under a
    projective camera without distortion or a pole on their segment.
    Use one Cartesian coordinate of the image, not Euclidean distances.
    Return None if order cannot be guaranteed throughout the error boxes.
    Including 4/3 is only a necessary check, not calibration or validation.
    """
    radius = _error(error_px)
    if type(coordinates) is not tuple or len(coordinates) != 4:
        raise ValueError('Expected four ordered scalar coordinates')
    values = tuple(_number(v) for v in coordinates)
    if values[0] > values[-1]:
        values = tuple(-v for v in values)
    boxes = tuple((v-radius, v+radius) for v in values)
    if any(a[1] >= b[0] for a, b in zip(boxes, boxes[1:])):
        return None
    a, b, c, d = boxes
    # For strictly ordered a<b<c<d, the ratio decreases in a and c,
    # increases in b and d. The extremizing endpoints are exact.
    return _ratio(a[1], b[0], c[1], d[0]), _ratio(a[0], b[1], c[0], d[1])
