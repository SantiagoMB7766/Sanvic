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


def rotated_radii(
    half_extents_um: tuple[int, int], *, sin_cap: tuple[int, int],
) -> tuple[int, int]:
    """Outer radii of a planar box with |sin(angle)| <= p/q in boundary axes.

    The box is about the same reference as material_support. Extents must
    enclose the entire region and the bound must hold between observations.
    No tilt, depth or camera uncertainty is inferred from this planar model.
    """
    from math import isqrt

    if (type(half_extents_um) is not tuple or len(half_extents_um) != 2
            or any(type(v) is not int or not 0 <= v <= 10**12 for v in half_extents_um)
            or type(sin_cap) is not tuple or len(sin_cap) != 2
            or any(type(v) is not int for v in sin_cap)
            or not 0 <= sin_cap[0] <= sin_cap[1] <= 10**12 or not sin_cap[1]):
        raise ValueError("Invalid planar box or sine bound")
    p, q = sin_cap
    a, b = half_extents_um
    diagonal2 = a*a + b*b

    def ceil_root(n):
        return 0 if n == 0 else isqrt(n-1) + 1

    def extent(u, v):
        # Maximum of u*sqrt(1-s*s)+v*s occurs at v/hypot(u,v)
        # or the upper endpoint. Compare squares and round only outwards.
        if p*p*diagonal2 >= v*v*q*q:
            return ceil_root(diagonal2)
        return (ceil_root(u*u*(q*q-p*p)) + v*p + q-1) // q

    result = extent(a, b), extent(b, a)
    if max(result) > 10**12:
        raise ValueError("Radius outside material support range")
    return result


def cylinder_radii(radius_um: int, half_height_um: int, *, tilt_sine: tuple[int, int]):
    """Outer planar radii about the projected cylinder centre, under orthogonal projection.

    The axis can tilt away from the plane normal by an externally bounded
    sine, in any azimuth. Along a planar unit direction its absolute scalar
    component s is at most that sine. The axial interval contributes h*s,
    the perpendicular disk contributes r*sqrt(1-s*s). Never apply directly
    to perspective pixels or an off-centre mark.
    """
    outer, _ = rotated_radii((radius_um, half_height_um), sin_cap=tilt_sine)
    return outer, outer


def perspective_radii(
    offsets_um: tuple[int, int, int],
    *,
    min_reference_depth_um: int,
    reference_normalized_caps: tuple[tuple[int, int], tuple[int, int]],
):
    """Outer radii in undistorted normalized pinhole image coordinates.

    Offsets bound every material point relative to the reference in CAMERA
    axes, including between observations. Reference depth and absolute
    normalized reference coordinates must be independently bounded throughout.
    This does not infer a 3D region, physical motion or identity from pixels.
    """
    from fractions import Fraction

    if (type(offsets_um) is not tuple or len(offsets_um) != 3
            or any(type(v) is not int or not 0 <= v <= 10**12 for v in offsets_um)
            or type(min_reference_depth_um) is not int
            or not offsets_um[2] < min_reference_depth_um <= 10**12
            or type(reference_normalized_caps) is not tuple
            or len(reference_normalized_caps) != 2):
        raise ValueError("Invalid exterior offsets or reference depth")
    caps = []
    for cap in reference_normalized_caps:
        if (type(cap) is not tuple or len(cap) != 2
                or any(type(v) is not int for v in cap)
                or not 0 <= cap[0] <= 10**12 or not 0 < cap[1] <= 10**12):
            raise ValueError("Invalid normalized reference cap")
        caps.append(Fraction(*cap))
    x, y, z = offsets_um
    depth = min_reference_depth_um-z
    return (x + caps[0]*z)/depth, (y + caps[1]*z)/depth
