"""Temporal support for scalar zero and finite segment contact, offline only."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from sanvic.offline_motion_envelope import (
    MotionEnvelope,
    MotionSample,
    global_motion_envelope,
)

_Windows = tuple[tuple[Fraction, Fraction], ...]


@dataclass(frozen=True, slots=True)
class ZeroSupport:
    status: Literal["bounded", "unobserved", "inconsistent"]
    windows_ns: _Windows = ()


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
    return ZeroSupport("bounded", _target_times(samples, speed_um_s, envelope, 0, 0))


def _target_times(
    samples: tuple[MotionSample, ...],
    speed_um_s: int,
    envelope: MotionEnvelope,
    left: int | None,
    right: int | None,
) -> _Windows:
    """Closed target interval, possibly unbounded on one side. Feasible input only."""
    assert envelope.minimum_um is not None and envelope.maximum_um is not None
    if (right is not None and envelope.minimum_um > right) or (
        left is not None and envelope.maximum_um < left
    ):
        return ()
    if speed_um_s == 0:
        return (
            (Fraction(samples[0].timestamp_ns), Fraction(samples[-1].timestamp_ns)),
        )

    # Reachable bands at t already have a common point by feasibility.
    # Their intersection meets the target iff every band meets it (closed
    # intervals in one dimension). In a gap all past constraints are
    # lower bounds, all future constraints upper bounds. Keep V*t integral.
    def radius(row: MotionSample) -> int:
        assert row.bounds_um is not None
        lo, hi = row.bounds_um
        return (
            max(
                0,
                lo - right if right is not None else 0,
                left - hi if left is not None else 0,
            )
            * 1_000_000_000
        )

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
    return tuple((Fraction(a, speed_um_s), Fraction(b, speed_um_s)) for a, b in merged)


def _intersect(first: _Windows, second: _Windows) -> _Windows:
    i = j = 0
    common = []
    while i < len(first) and j < len(second):
        a, b = first[i]
        c, d = second[j]
        if max(a, c) <= min(b, d):
            common.append((max(a, c), min(b, d)))
        if b <= d:
            i += 1
        if d <= b:
            j += 1
    return tuple(common)


@dataclass(frozen=True, slots=True)
class SegmentSupport:
    status: Literal["bounded", "unobserved", "inconsistent"]
    windows_ns: _Windows = ()
    forced_direction: Literal[-1, 1] | None = None


def finite_segment_support(
    normal: tuple[MotionSample, ...],
    tangent: tuple[MotionSample, ...],
    *,
    segment_um: tuple[int, int],
    normal_speed_um_s: int,
    tangent_speed_um_s: int,
    max_gap_ns: int,
) -> SegmentSupport:
    """Contact with x=0, left <= y <= right, for one persistent coordinate.

    Use a fixed orthogonal frame and externally justified component bounds.
    Windows are exact for the Cartesian product of the two scalar path sets,
    an outer bound if additional constraints couple the axes. Direction is
    sufficient only: strict opposite endpoint bands and no possible zero
    outside the open segment. None does not exclude crossing. No object
    identity, unique event, speed measurement or physical admission implied.
    """
    return _segment_support(
        normal, tangent, segment_um=segment_um, normal_speed_um_s=normal_speed_um_s,
        tangent_speed_um_s=tangent_speed_um_s, max_gap_ns=max_gap_ns, radii_um=(0, 0),
    )


def _segment_support(
    normal: tuple[MotionSample, ...],
    tangent: tuple[MotionSample, ...],
    *,
    segment_um: tuple[int, int],
    normal_speed_um_s: int,
    tangent_speed_um_s: int,
    max_gap_ns: int,
    radii_um: tuple[int, int],
) -> SegmentSupport:
    """Shared point/region computation; radii validated by the caller."""
    if (
        type(segment_um) is not tuple
        or len(segment_um) != 2
        or any(type(x) is not int or abs(x) > 10**12 for x in segment_um)
        or segment_um[0] >= segment_um[1]
    ):
        raise ValueError("Invalid finite segment")
    nx = global_motion_envelope(
        normal, speed_um_s=normal_speed_um_s, max_gap_ns=max_gap_ns
    )
    ty = global_motion_envelope(
        tangent, speed_um_s=tangent_speed_um_s, max_gap_ns=max_gap_ns
    )
    if len(normal) != len(tangent) or any(
        x.index != y.index or x.timestamp_ns != y.timestamp_ns
        for x, y in zip(normal, tangent, strict=True)
    ):
        raise ValueError("Unaligned axes")
    if "unobserved" in (nx.status, ty.status):
        return SegmentSupport("unobserved")
    if "inconsistent" in (nx.status, ty.status):
        return SegmentSupport("inconsistent")
    rx, ry = radii_um
    near = _target_times(normal, normal_speed_um_s, nx, -rx, rx)
    if not near:
        return SegmentSupport("bounded")

    def hits(lo: int | None, hi: int | None) -> _Windows:
        return _intersect(
            near, _target_times(tangent, tangent_speed_um_s, ty, lo, hi)
        )

    left, right = segment_um
    windows = hits(left - ry, right + ry)
    start, end = normal[0].bounds_um, normal[-1].bounds_um
    assert start is not None and end is not None
    direction: Literal[-1, 1] | None = None
    if start[1] < -rx and end[0] > rx:
        direction = 1
    elif end[1] < -rx and start[0] > rx:
        direction = -1
    if direction is not None and (
        not windows or left + ry >= right - ry
        or hits(None, left + ry) or hits(right - ry, None)
    ):
        direction = None
    return SegmentSupport("bounded", windows, direction)
