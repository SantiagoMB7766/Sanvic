"""Outer support for a persistent region around a reference trajectory."""

from sanvic.offline_motion_envelope import MotionSample, global_motion_envelope
from sanvic.offline_temporal_bounds import (
    SegmentSupport,
    _intersect,
    _target_times,
    finite_segment_support,
)


def material_support(
    normal: tuple[MotionSample, ...],
    tangent: tuple[MotionSample, ...],
    *,
    segment_um: tuple[int, int],
    normal_speed_um_s: int,
    tangent_speed_um_s: int,
    max_gap_ns: int,
    radii_um: tuple[int, int],
) -> SegmentSupport:
    """Bound possible contact times for any point and certify passage for all.

    Caller must independently bound the reference motion and the offsets
    of every persistent, continuous material point at ALL times, including
    between samples, in one fixed boundary frame. No rigidity or velocity
    bound on the offsets is assumed. The reference need not be material.
    A direction does not imply simultaneous passage or unique crossing.
    """
    if (type(radii_um) is not tuple or len(radii_um) != 2
            or any(type(r) is not int or not 0 <= r <= 10**12 for r in radii_um)):
        raise ValueError("Invalid exterior radii")
    rx, ry = radii_um
    # Keep exactly the point routine's admission, alignment and gap rules.
    point = finite_segment_support(
        normal, tangent, segment_um=segment_um, normal_speed_um_s=normal_speed_um_s,
        tangent_speed_um_s=tangent_speed_um_s, max_gap_ns=max_gap_ns,
    )
    if point.status != "bounded" or not (rx or ry):
        return point
    nx = global_motion_envelope(normal, speed_um_s=normal_speed_um_s, max_gap_ns=max_gap_ns)
    ty = global_motion_envelope(tangent, speed_um_s=tangent_speed_um_s, max_gap_ns=max_gap_ns)
    near = _target_times(normal, normal_speed_um_s, nx, -rx, rx)
    if not near:
        return SegmentSupport("bounded")

    def hits(lo, hi):
        possible = _target_times(tangent, tangent_speed_um_s, ty, lo, hi)
        return _intersect(near, possible)

    a, b = segment_um
    windows = hits(a - ry, b + ry)
    start, end = normal[0].bounds_um, normal[-1].bounds_um
    assert start is not None and end is not None
    direction = None
    if start[1] < -rx and end[0] > rx:
        direction = 1
    elif end[1] < -rx and start[0] > rx:
        direction = -1
    if direction is not None and (
        not windows or a + ry >= b - ry or hits(None, a + ry) or hits(b - ry, None)
    ):
        direction = None
    return SegmentSupport("bounded", windows, direction)
