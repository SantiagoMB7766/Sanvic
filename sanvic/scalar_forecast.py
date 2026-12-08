"""Bounded experimental linear forecast of a normalized physical signal."""

from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class Forecast:
    value: float | None
    slope: float | None
    prediction_std: float | None
    samples: int
    reason: str


def _number(value: float, lower: float, upper: float) -> bool:
    return type(value) in (float, int) and lower <= value <= upper


class ScalarForecast:
    """One contiguous segment; centered square-root least squares, O(1) state.

    For scalar measurements of non-person objects in controlled experiments.
    No association of observations, probabilities of events or identities.
    """

    def __init__(self) -> None:
        self._last: float | None = None
        self._reset(0.0)

    def _reset(self, timestamp: float) -> None:
        self._origin = timestamp
        self._n = 0
        self._mt = self._my = 0.0
        self._time_norm = self._projected_y = self._residual_norm = 0.0

    def observe(self, timestamp: float, value: float) -> None:
        if not _number(timestamp, 0, 1e12) or not _number(value, 0, 1):
            raise ValueError("invalid timestamp or normalized observation")
        if self._last is not None and timestamp <= self._last:
            raise ValueError("timestamps must increase strictly")
        if (self._last is None or timestamp - self._last > 0.5
                or timestamp - self._origin > 4.0 or self._n >= 64):
            self._reset(timestamp)
        t = timestamp - self._origin
        self._n += 1
        dt, dy = t - self._mt, value - self._my
        if self._n > 1:
            # Recentering adds the rank-one row sqrt((n-1)/n) * (dt, dy).
            # Rotate it into the existing triangular factor. Accumulate the
            # orthogonal residual directly: Syy - Sxy**2/Sxx can cancel a
            # small, nonzero residual and falsely report zero uncertainty.
            weight = math.sqrt((self._n - 1) / self._n)
            x, y = weight * dt, weight * dy
            norm = math.hypot(self._time_norm, x)
            cosine, sine = self._time_norm / norm, x / norm
            residual = cosine * y - sine * self._projected_y
            self._projected_y = cosine * self._projected_y + sine * y
            self._time_norm = norm
            # Keep norms, not squares, so tiny signals do not lose their
            # residual variance to underflow before taking its square root.
            self._residual_norm = math.hypot(self._residual_norm, residual)
        self._mt += dt / self._n
        self._my += dy / self._n
        self._last = timestamp

    def predict(self, horizon: float, *, max_std: float = 0.08) -> Forecast:
        if not _number(horizon, 0, 1) or not _number(max_std, 0, 1):
            raise ValueError("invalid forecast horizon or residual limit")
        n = self._n
        if self._last is None or n < 3 or self._last - self._origin < 0.1:
            return Forecast(None, None, None, n, "insufficient_history")
        if self._time_norm <= 0:
            return Forecast(None, None, None, n, "degenerate_time")
        slope = self._projected_y / self._time_norm
        offset = (self._last - self._origin) + horizon - self._mt
        value = self._my + slope * offset
        # Combine the dimensionless factors before scaling the residual.
        # Dividing a subnormal residual first can round to zero even when
        # the final prediction deviation is representable.
        factor = math.hypot(math.sqrt(1 + 1 / n), offset / self._time_norm) / math.sqrt(n - 2)
        std = self._residual_norm * factor
        if not (math.isfinite(value) and math.isfinite(slope) and math.isfinite(std)):
            return Forecast(None, None, None, n, "numeric_failure")
        if not 0 <= value <= 1:
            return Forecast(None, slope, std, n, "outside_domain")
        if std > max_std:
            return Forecast(None, slope, std, n, "uncertain")
        return Forecast(value, slope, std, n, "linear_estimate")
