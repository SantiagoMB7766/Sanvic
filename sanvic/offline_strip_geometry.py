"""Image-band diagnostics, not metric calibration or a physical event."""

from dataclasses import dataclass
from math import isfinite


def _number(value: object) -> bool:
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class StripEnvelope:
    """Image x bounds of both strip edges over the relevant image domain.

    Pixel coordinates must use the same domain as the projected object.
    Edge bounds are supplied by the caller, not certified by this class.
    Width is a physical measurement; ratios are only apparent scales.
    """

    left_min: float
    left_max: float
    right_min: float
    right_max: float
    width_mm: float

    def __post_init__(self) -> None:
        a, b, c, d, w = (self.left_min, self.left_max, self.right_min,
                         self.right_max, self.width_mm)
        if (not all(_number(v) for v in (a, b, c, d, w))
                or not 0 <= a <= b < c <= d <= 1_000_000
                or c-b < 1 or not 1 <= w <= 1_000_000):
            raise ValueError('Invalid strip envelope')

    def apparent_scale(self) -> tuple[float, float]:
        """Range of nominal width / apparent width, not plane calibration."""
        return (self.width_mm / (self.right_max-self.left_min),
                self.width_mm / (self.right_min-self.left_max))

    def classify(self, bounds: tuple[float, float] | None) -> str:
        """Classify an exterior image interval; touching edges is uncertain.

        Even an inside result is only about the supplied image projection.
        No physical footprint, continuity, centre-line contact or event.
        """
        if bounds is None:
            return 'unknown'
        if (type(bounds) is not tuple or len(bounds) != 2
                or not all(_number(v) for v in bounds)
                or not 0 <= bounds[0] <= bounds[1] <= 1_000_000):
            raise ValueError('Invalid object projection')
        lo, hi = bounds
        if hi < self.left_min:
            return 'left'
        if lo > self.right_max:
            return 'right'
        if lo > self.left_max and hi < self.right_min:
            return 'inside'
        return 'unknown'
