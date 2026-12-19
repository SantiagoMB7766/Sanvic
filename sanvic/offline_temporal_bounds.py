"""Possible zero times of a single externally bounded scalar, offline only."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from sanvic.offline_motion_envelope import MotionSample, global_motion_envelope


@dataclass(frozen=True, slots=True)
class ZeroSupport:
    status: Literal["bounded", "unobserved", "inconsistent"]
    windows_ns: tuple[tuple[Fraction, Fraction], ...] = ()


def possible_zero_times(
    samples: tuple[MotionSample, ...], *, speed_um_s: int, max_gap_ns: int
) -> ZeroSupport:
    """Closed union of times t for which some feasible path satisfies x(t)=0.

    Same preconditions as global_motion_envelope. Different times can require
    different paths. Neither contact nor a change of side is inferred.
    """
    envelope = global_motion_envelope(
        samples, speed_um_s=speed_um_s, max_gap_ns=max_gap_ns
    )
    if envelope.status != "bounded":
        return ZeroSupport(envelope.status)
    assert envelope.minimum_um is not None and envelope.maximum_um is not None
    if envelope.minimum_um > 0 or envelope.maximum_um < 0:
        return ZeroSupport("bounded")
    if speed_um_s == 0:
        return ZeroSupport(
            "bounded",
            ((Fraction(samples[0].timestamp_ns), Fraction(samples[-1].timestamp_ns)),),
        )

    # Adding (t, 0) to feasible bands requires and suffices that each
    # distance(0, band_i) <= V |t-t_i|. In a gap all past constraints are
    # lower bounds, all future constraints upper bounds. Keep V*t integral.
    def radius(row: MotionSample) -> int:
        assert row.bounds_um is not None
        lo, hi = row.bounds_um
        return max(0, lo, -hi) * 1_000_000_000

    suffix = [0] * len(samples)
    upper = samples[-1].timestamp_ns * speed_um_s
    for i in range(len(samples) - 1, 0, -1):
        row = samples[i]
        upper = min(upper, row.timestamp_ns * speed_um_s - radius(row))
        suffix[i] = upper

    merged: list[tuple[int, int]] = []
    lower = 0
    for i in range(len(samples) - 1):
        row = samples[i]
        lower = max(lower, row.timestamp_ns * speed_um_s + radius(row))
        upper = suffix[i + 1]
        if lower <= upper:
            if merged and merged[-1][1] == lower:
                merged[-1] = (merged[-1][0], upper)
            else:
                merged.append((lower, upper))
    return ZeroSupport(
        "bounded",
        tuple((Fraction(a, speed_um_s), Fraction(b, speed_um_s)) for a, b in merged),
    )
