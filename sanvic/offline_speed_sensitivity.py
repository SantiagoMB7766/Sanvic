"""Sensitivity of the offline finite-segment certificate, never speed estimation."""

from dataclasses import dataclass
from typing import Literal

from sanvic.offline_motion_envelope import MotionSample
from sanvic.offline_temporal_bounds import finite_segment_support


@dataclass(frozen=True, slots=True)
class SpeedSensitivity:
    status: Literal["bounded", "unobserved", "inconsistent"]
    first_feasible_um_s: int | None = None
    first_uncertified_um_s: int | None = None
    direction_at_first: Literal[-1, 1] | None = None


def tangent_sensitivity(
    normal: tuple[MotionSample, ...],
    tangent: tuple[MotionSample, ...],
    *,
    segment_um: tuple[int, int],
    normal_speed_um_s: int,
    search_limit_um_s: int,
    max_gap_ns: int,
) -> SpeedSensitivity:
    """Find transitions on the closed integer grid from zero to search_limit_um_s.

    Increasing the tangential limit only enlarges its path set. Once feasible,
    any witness reaching either closed exterior at a possible normal zero
    persists. Strict normal endpoint signs are independent of this limit.
    Thus the existing sufficient certificate cannot return after it is lost.
    None for the second transition on bounded input means beyond the grid.
    Inconsistent means no feasible pair on this grid. Never infer a physical
    speed bound from the transition or interpret abstention as no crossing.
    """
    def evaluate(speed):
        return finite_segment_support(
            normal, tangent, segment_um=segment_um, normal_speed_um_s=normal_speed_um_s,
            tangent_speed_um_s=speed, max_gap_ns=max_gap_ns,
        )

    upper = evaluate(search_limit_um_s)
    if upper.status != "bounded":
        return SpeedSensitivity(upper.status)

    def first(low, high, predicate):
        # The predicate is true at high. Discard only a proven false prefix.
        while low < high:
            mid = (low + high) // 2
            if predicate(evaluate(mid)):
                high = mid
            else:
                low = mid + 1
        return low

    start = first(0, search_limit_um_s, lambda row: row.status == "bounded")
    if upper.forced_direction is not None:
        return SpeedSensitivity("bounded", start, None, upper.forced_direction)
    stop = first(start, search_limit_um_s, lambda row: row.forced_direction is None)
    direction = None if start == stop else evaluate(start).forced_direction
    return SpeedSensitivity("bounded", start, stop, direction)
