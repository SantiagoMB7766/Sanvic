"""Exact scalar temporal support with an externally supplied speed bound."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

_NS = 1_000_000_000
_MAX_NS = (1 << 63) - 1
_MAX_UM = 10**12
_MAX_SAMPLES = 4096


@dataclass(frozen=True, slots=True)
class MotionSample:
    index: int
    timestamp_ns: int
    bounds_um: tuple[int, int] | None


@dataclass(frozen=True, slots=True)
class MotionEnvelope:
    status: Literal['bounded', 'inconsistent', 'unobserved']
    minimum_um: Fraction | None = None
    maximum_um: Fraction | None = None


def global_motion_envelope(
    samples: tuple[MotionSample, ...], *, speed_um_s: int, max_gap_ns: int,
) -> MotionEnvelope:
    """Tight extrema over all scalar Lipschitz paths through closed bands.

    All rows must describe the same independently identified scalar physical
    coordinate, with externally bounded error and absolute speed over the
    entire interval. Caller must establish observation continuity. None,
    skipped indices or gaps invalidate coverage; ties/reversal are errors.
    Only the interval from first to last sample is covered, never the tail.
    A negative maximum excludes even touching zero for this scalar, not a
    physical event without those external hypotheses. Empty feasible sets
    are inconsistent, not negative evidence. O(n) time and O(n) metadata.
    Integer arithmetic in um*ns units; fractions only at the two extrema.
    """
    if (type(samples) is not tuple or not 2 <= len(samples) <= _MAX_SAMPLES
            or type(speed_um_s) is not int or not 0 <= speed_um_s <= _MAX_UM
            or type(max_gap_ns) is not int or not 0 < max_gap_ns <= _MAX_NS):
        raise ValueError('Invalid motion envelope parameters')
    lower: list[int] = []
    upper: list[int] = []
    reaches: list[int] = []
    previous = None
    incomplete = False
    for row in samples:
        if (type(row) is not MotionSample or type(row.index) is not int
                or type(row.timestamp_ns) is not int
                or not 0 <= row.index <= _MAX_NS or not 0 <= row.timestamp_ns <= _MAX_NS):
            raise ValueError('Invalid motion sample')
        if previous is not None:
            gap = row.timestamp_ns - previous.timestamp_ns
            if row.index <= previous.index or gap <= 0:
                raise ValueError('Invalid motion sample order')
            incomplete |= row.index != previous.index + 1 or gap > max_gap_ns
            reaches.append(speed_um_s * gap)
        previous = row
        band = row.bounds_um
        if band is None:
            incomplete = True
            lower.append(0)
            upper.append(0)
            continue
        if (type(band) is not tuple or len(band) != 2
                or any(type(v) is not int or abs(v) > _MAX_UM for v in band)
                or band[0] > band[1]):
            raise ValueError('Invalid motion interval')
        lower.append(band[0] * _NS)
        upper.append(band[1] * _NS)
    if incomplete:
        return MotionEnvelope('unobserved')
    for i, reach in enumerate(reaches, 1):
        lower[i] = max(lower[i], lower[i-1] - reach)
        upper[i] = min(upper[i], upper[i-1] + reach)
    for i in range(len(reaches)-1, -1, -1):
        reach = reaches[i]
        lower[i] = max(lower[i], lower[i+1] - reach)
        upper[i] = min(upper[i], upper[i+1] + reach)
    if any(a > b for a, b in zip(lower, upper, strict=True)):
        return MotionEnvelope('inconsistent')
    # Adjacent tightened cones meet within their gap. Their extremum is
    # the half-sum of both endpoints minus/plus the reachable displacement.
    minimum = min(lower[i] + lower[i+1] - r for i, r in enumerate(reaches))
    maximum = max(upper[i] + upper[i+1] + r for i, r in enumerate(reaches))
    return MotionEnvelope('bounded', Fraction(minimum, 2*_NS), Fraction(maximum, 2*_NS))
