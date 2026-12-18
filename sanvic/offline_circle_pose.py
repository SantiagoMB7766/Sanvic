"""Nominal inverse geometry of a calibrated circular rim, offline only."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite, sqrt

import numpy as np

Vec3 = tuple[float, float, float]
Interval = tuple[float, float]


@dataclass(frozen=True, slots=True)
class CirclePose:
    center_mm: Vec3
    normal: Vec3  # Unoriented plane: both axial signs remain admissible.


def circle_poses(cone: np.ndarray, radius_mm: float) -> tuple[CirclePose, ...]:
    """Recover circular sections of a calibrated ray cone x.T @ cone @ x = 0.

    For an image conic C and intrinsic matrix K, cone = K.T @ C @ K.
    Camera coordinates have positive z in front of the camera. The two
    circular sections are returned at the supplied radius; normal sign is
    arbitrary. Input must represent an ellipse of a single circular rim.
    This float64 nominal inverse is NOT an uncertainty or association bound.
    """
    q = np.asarray(cone, dtype=np.float64)
    if q.shape != (3, 3) or not np.isfinite(q).all():
        raise ValueError("Expected finite 3x3 cone")
    if not isfinite(radius_mm) or not 0 < radius_mm <= 1e9:
        raise ValueError("Expected positive radius")
    scale = np.max(np.abs(q))
    if scale == 0:
        raise ValueError("Zero cone")
    q = q / scale
    eps = 64 * np.finfo(np.float64).eps
    if np.max(np.abs(q - q.T)) > eps:
        raise ValueError("Cone must be symmetric")
    q = (q + q.T) * 0.5
    eig, basis = np.linalg.eigh(q)
    if eig[1] < 0:
        eig, basis = -eig[::-1], basis[:, ::-1]
    lo, mid, hi = eig
    if not (lo < -eps and mid > eps and hi >= mid):
        raise ValueError("Degenerate or ill-conditioned elliptic cone")
    a = sqrt((hi - mid) / (hi - lo))
    b = sqrt((mid - lo) / (hi - lo))
    k = radius_mm * sqrt(-hi * lo)
    result = []
    for sign in ((1,) if a == 0 else (1, -1)):
        n = a * basis[:, 2] + sign * b * basis[:, 0]
        center = k * (a / hi * basis[:, 2] + sign * b / lo * basis[:, 0])
        if center[2] < 0:
            center = -center
        # All rim points must be in front of the camera.
        z_extent = radius_mm * sqrt(max(0.0, 1.0 - n[2] ** 2))
        if not np.isfinite(center).all() or center[2] <= z_extent:
            raise ValueError("Circle is not strictly in front of camera")
        result.append(CirclePose(tuple(map(float, center)), tuple(map(float, n))))
    return tuple(result)


def axial_support(
    pose: CirclePose, ray: Vec3, *, length_mm: float, radius_mm: float
) -> tuple[Interval | None, Interval | None]:
    """Axial intervals for both signed axes; intersect ray with a solid cylinder.

    The material radius is bounded above, not required to equal rim radius.
    None denotes an empty nominal intersection. No continuity, uncertainty
    or physical exclusion is certified; near tangency is numerically sensitive.
    """
    c, n, r = (np.asarray(v, dtype=np.float64) for v in (pose.center_mm, pose.normal, ray))
    if any(v.shape != (3,) or not np.isfinite(v).all() for v in (c, n, r)):
        raise ValueError("Expected finite three-vectors")
    if not (0 < length_mm <= 1e9 and 0 <= radius_mm <= 1e9):
        raise ValueError("Invalid cylinder dimensions")
    if np.max(np.abs(c)) > 1e9 or abs(np.linalg.norm(n) - 1) > 1e-12 or r[2] <= 0:
        raise ValueError("Expected unit normal and forward ray")
    r = r / np.max(np.abs(r))
    r = r / np.linalg.norm(r)
    d, e = float(n @ r), float(n @ c)
    # Use cross products to form the radial quadratic without subtracting
    # two nearly equal projections along the cylinder axis.
    u, v = np.cross(n, r), np.cross(n, c)
    a = float(u @ u)
    if a == 0:
        if np.linalg.norm(v) > radius_mm:
            return None, None
        tlo, thi = 0.0, float("inf")
    else:
        if a < np.finfo(np.float64).eps ** 2:
            raise ValueError("Ill-conditioned near-parallel ray")
        t0 = float(u @ v) / a
        dist = float(np.linalg.norm(v - t0 * u))
        if dist > radius_mm:
            return None, None
        half = sqrt((radius_mm - dist) * (radius_mm + dist)) / sqrt(a)
        tlo, thi = max(0.0, t0 - half), t0 + half
        if thi < tlo:
            return None, None
    if d == 0:
        lo = hi = -e
    else:
        p, q = d * tlo - e, d * thi - e
        lo, hi = min(p, q), max(p, q)

    def clip(a: float, b: float) -> Interval | None:
        a, b = max(0.0, a), min(length_mm, b)
        return (a, b) if a <= b else None

    return clip(lo, hi), clip(-hi, -lo)


def common_axial_support(
    frames: Iterable[Iterable[Interval] | None], *, length_mm: float
) -> tuple[Interval, ...] | None:
    """Intersect unions of nominal axial intervals across observed frames.

    A frame must contain every surviving pose/sign/association alternative.
    None is missing evidence, an empty iterable is nominal incompatibility.
    Missing evidence or an empty run takes precedence over incompatibility.
    Independent choices per frame relax pose continuity; no physical bound.
    """
    if not 0 < length_mm <= 1e9:
        raise ValueError("Invalid length")
    current = [(0.0, length_mm)]
    seen = missing = False
    for frame in frames:
        seen = True
        if frame is None:
            missing = True
            continue
        merged: list[Interval] = []
        for lo, hi in sorted(frame):
            if not 0 <= lo <= hi <= length_mm:
                raise ValueError("Invalid axial interval")
            if merged and lo <= merged[-1][1]:
                merged[-1] = merged[-1][0], max(hi, merged[-1][1])
            else:
                merged.append((lo, hi))
        intersection = []
        i = j = 0
        while i < len(current) and j < len(merged):
            a, b = current[i]
            c, d = merged[j]
            if max(a, c) <= min(b, d):
                intersection.append((max(a, c), min(b, d)))
            if b <= d:
                i += 1
            if d <= b:
                j += 1
        current = intersection
    return tuple(current) if seen and not missing else None
