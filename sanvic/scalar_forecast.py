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
    """One contiguous segment; centered online least squares, O(1) state.

    For scalar measurements of non-person objects in controlled experiments.
    No association of observations, probabilities of events or identities.
    """

    def __init__(self) -> None:
        self._last: float | None = None
        self._reset(0.0)

    def _reset(self, timestamp: float) -> None:
        self._origin = timestamp
        self._n = 0
        self._mt = self._my = self._sxx = self._sxy = self._syy = 0.0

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
        self._mt += dt / self._n
        self._my += dy / self._n
        self._sxx += dt * (t - self._mt)
        self._sxy += dt * (value - self._my)
        self._syy += dy * (value - self._my)
        self._last = timestamp

    def predict(self, horizon: float, *, max_std: float = 0.08) -> Forecast:
        if not _number(horizon, 0, 1) or not _number(max_std, 0, 1):
            raise ValueError("invalid forecast horizon or residual limit")
        n = self._n
        if self._last is None or n < 3 or self._last - self._origin < 0.1:
            return Forecast(None, None, None, n, "insufficient_history")
        if self._sxx <= 0:
            return Forecast(None, None, None, n, "degenerate_time")
        slope = self._sxy / self._sxx
        offset = (self._last - self._origin) + horizon - self._mt
        value = self._my + slope * offset
        residual = self._syy - slope * self._sxy
        # Exact residual sums are nonnegative; guard roundoff without
        # treating a materially inconsistent state as perfect evidence.
        if residual < -1e-12 * max(self._syy, abs(slope * self._sxy)):
            return Forecast(None, None, None, n, "numeric_failure")
        variance = max(0.0, residual) / (n - 2)
        std = math.sqrt(variance * (1 + 1 / n + offset**2 / self._sxx))
        if not (math.isfinite(value) and math.isfinite(slope) and math.isfinite(std)):
            return Forecast(None, None, None, n, "numeric_failure")
        if not 0 <= value <= 1:
            return Forecast(None, slope, std, n, "outside_domain")
        if std > max_std:
            return Forecast(None, slope, std, n, "uncertain")
        return Forecast(value, slope, std, n, "linear_estimate")
