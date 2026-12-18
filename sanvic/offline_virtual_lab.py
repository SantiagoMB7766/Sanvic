"""Small exact kinematic DEV fixtures; no real-event certification."""

from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import product
from typing import Iterator

import cv2
import numpy as np

Point = tuple[Q, Q, Q]
Pixel = tuple[Q, Q]
GATE_X = Q(1)
GATE_DEPTH = (Q(7), Q(9))


@dataclass(frozen=True)
class Scene:
    name: str
    group: str
    x: Q = Q(3, 5)
    vx: Q = Q(0)
    ax: Q = Q(0)
    depth: Q = Q(8)
    scale: Q = Q(1)
    tilt_rate: Q = Q(0)
    yaw_rate: Q = Q(0)
    camera_vx: Q = Q(0)
    hidden_at: tuple[Q, ...] = ()


@dataclass(frozen=True)
class Truth:
    position: Point
    velocity: Point
    acceleration: Point
    dimensions: Point
    tilt: tuple[Q, Q]
    yaw: tuple[Q, Q]
    camera_x: Q
    vertices: tuple[Point, ...]
    base: tuple[Point, ...]


def _rotation(p: Q) -> tuple[Q, Q]:
    return (1 - p * p) / (1 + p * p), 2 * p / (1 + p * p)


def truth_at(scene: Scene, t: Q) -> Truth:
    """Coordinates in metres, time in seconds; exact rational fixture poses."""
    if not isinstance(t, Q) or not 0 <= t <= 1 or scene.scale <= 0:
        raise ValueError("expected rational time in [0, 1] and positive scale")
    s = scene.scale
    x = s * (scene.x + scene.vx * t + scene.ax * t * t / 2)
    z = s * scene.depth
    ct, st = _rotation(scene.tilt_rate * t)
    cy, sy = _rotation(scene.yaw_rate * t)
    base, vertices = [], []
    for dx, dy, dz in product((-s / 10, s / 10), (Q(0), 2 * s), (-s / 10, s / 10)):
        u, w = cy * dx + sy * dz, -sy * dx + cy * dz
        point = (x + ct * u + st * dy, -st * u + ct * dy, z + w)
        vertices.append(point)
        if dy == 0:
            base.append(point)
    return Truth((x, Q(0), z), (s * (scene.vx + scene.ax * t), Q(0), Q(0)),
                 (s * scene.ax, Q(0), Q(0)), (s / 5, 2 * s, s / 5),
                 (ct, st), (cy, sy), scene.camera_vx * t, tuple(vertices), tuple(base))


def base_side(truth: Truth) -> str:
    """Fixture-specific finite gate relation, not the adopted T01 event."""
    xs, _, zs = zip(*truth.base)
    lo, hi = GATE_DEPTH
    if max(zs) < lo or min(zs) > hi:
        return "outside_depth"
    if min(zs) < lo or max(zs) > hi:
        return "depth_partial"
    if max(xs) < GATE_X:
        return "left"
    if min(xs) > GATE_X:
        return "right"
    return "straddling_or_touching"


def _project(point: Point, camera_x: Q) -> Pixel:
    x, y, z = point
    if z <= 0:
        raise ValueError("point behind camera")
    return 80 + 160 * (x - camera_x) / z, 90 - 160 * y / z


def render(scene: Scene, t: Q) -> np.ndarray:
    """Only pixels leave the observation path; no truth/label metadata."""
    truth = truth_at(scene, t)
    image = np.zeros((128, 160, 3), dtype=np.uint8)
    gate = [_project((GATE_X, Q(-1, 5), z), truth.camera_x) for z in GATE_DEPTH]
    cv2.line(image, tuple(map(round, gate[0])), tuple(map(round, gate[1])), (100, 100, 100), 1)
    if t not in scene.hidden_at:
        points = np.array([tuple(map(round, _project(p, truth.camera_x)))
                           for p in truth.vertices], dtype=np.int32)
        cv2.fillConvexPoly(image, cv2.convexHull(points), (0, 220, 0))
    return image


def observations(scene: Scene, times: tuple[Q, ...]) -> Iterator[tuple[int, np.ndarray]]:
    """Stream BGR with exact integer nanosecond PTS; reject fractional ns."""
    previous = -1
    for t in times:
        if not isinstance(t, Q) or not 0 <= t <= 1:
            raise ValueError("expected rational time in [0, 1]")
        pts = t * 1_000_000_000
        if pts.denominator != 1 or pts <= previous:
            raise ValueError("expected strictly increasing integral nanosecond times")
        image = render(scene, t)
        previous = int(pts)
        yield previous, image


def fixtures() -> tuple[Scene, ...]:
    """Keep counterfactual variants together as groups, never as independent trials."""
    return (
        Scene("translation", "scale_pair", vx=Q(4, 5)),
        Scene("scaled_no_gate", "scale_pair", vx=Q(4, 5), scale=Q(1, 2)),
        Scene("tilt", "tilt", tilt_rate=Q(1, 2)),
        Scene("yaw", "yaw", yaw_rate=Q(1, 2)),
        Scene("still", "time_pair"),
        Scene("hidden_excursion", "time_pair", vx=Q(4), ax=Q(-8)),
        Scene("occluded_translation", "occlusion", vx=Q(4, 5), hidden_at=(Q(1, 2),)),
        Scene("camera_motion", "camera", camera_vx=Q(-4, 5)),
        Scene("partial", "partial", vx=Q(2, 5)),
    )


@dataclass(frozen=True)
class UprightSupport:
    """Outer intervals of an ideal, aligned cuboid in the fixture camera."""

    center_x: tuple[Q, Q]
    center_depth: tuple[Q, Q]
    base_x: tuple[Q, Q]
    base_depth: tuple[Q, Q]

    def __post_init__(self) -> None:
        for bounds in (self.center_x, self.center_depth, self.base_x, self.base_depth):
            if (type(bounds) is not tuple or len(bounds) != 2
                    or any(not isinstance(v, Q) for v in bounds) or bounds[0] > bounds[1]):
                raise ValueError("Invalid rational support interval")
        if not (self.base_x[0] <= self.center_x[0] <= self.center_x[1] <= self.base_x[1]
                and 0 < self.base_depth[0] <= self.center_depth[0]
                <= self.center_depth[1] <= self.base_depth[1]):
            raise ValueError("Base support must enclose center at positive depth")


def _line_support(lower, upper, lo: Q, hi: Q) -> tuple[Q, Q, Q, Q] | None:
    """Intersect positive-slope lower and upper affine envelopes."""
    # Each lower x bound must be <= each upper x bound. Their intersection
    # is exactly an interval of depth; all line slopes are positive.
    for a, b in lower:
        for c, d in upper:
            slope, offset = a - c, d - b
            if slope > 0:
                hi = min(hi, offset / slope)
            elif slope < 0:
                lo = max(lo, offset / slope)
            elif offset < 0:
                return None
    if lo > hi:
        return None
    xlo = max(a * lo + b for a, b in lower)
    xhi = min(a * hi + b for a, b in upper)
    return xlo, xhi, lo, hi


def upright_box_support(box: tuple[int, int, int, int], dimensions: Point) -> UprightSupport | None:
    """Conditioned exact support from a complete, rounded silhouette bounding box.

    Camera is the fixed ideal fixture camera. All vertices must be in front,
    on the positive-x side, and unclipped. Base is y=0, edges aligned with
    world axes, dimensions independently known. Every projected extremum
    must be rounded within 1/2 px; these are external hypotheses, not facts
    inferred from a green mask. Empty/unsupported input returns None; a
    feasible interval does not establish those hypotheses or continuity.
    """
    if (type(box) is not tuple or len(box) != 4 or any(type(v) is not int for v in box)
            or type(dimensions) is not tuple or len(dimensions) != 3
            or any(not isinstance(v, Q) or v <= 0 for v in dimensions)):
        raise ValueError("Expected integer box and positive rational dimensions")
    left, top, right, bottom = box
    if not (80 < left <= right < 159 and 0 < top < bottom == 90):
        return None
    width, height, depth = dimensions
    hx, hz = width / 2, depth / 2
    half = Q(1, 2)
    f = Q(160)
    q = 90 - top
    lo = hz + f * height / (q + half)
    hi = hz + f * height / (q - half)

    def lines(error: Q) -> tuple[tuple[Q, Q], tuple[Q, Q]]:
        a, b = (left - 80 + error) / f, (right - 80 + error) / f
        return (a, hx + a * hz), (b, -hx - b * hz)

    lower, upper = lines(-half), lines(half)
    bounds = _line_support(lower, upper, lo, hi)
    if bounds is None:
        return None
    xlo, xhi, lo, hi = bounds
    return UprightSupport((xlo, xhi), (lo, hi), (xlo - hx, xhi + hx), (lo - hz, hi + hz))


def _upright_interval_geometry(
    box: tuple[int, int, int, int],
    dimensions: tuple[tuple[Q, Q], tuple[Q, Q], tuple[Q, Q]],
    pixel_error: Q,
) -> tuple[Q, Q, Q, Q, Q, Q] | None:
    if (type(box) is not tuple or len(box) != 4 or any(type(v) is not int for v in box)
            or type(dimensions) is not tuple or len(dimensions) != 3
            or any(type(b) is not tuple or len(b) != 2
                   or any(not isinstance(v, Q) for v in b) or not 0 < b[0] <= b[1]
                   for b in dimensions)
            or not isinstance(pixel_error, Q) or pixel_error < 0):
        raise ValueError("Expected integer box and rational external intervals/error")
    left, top, right, bottom = box
    e = pixel_error
    if not (80 < left - e <= right + e < 159 and left <= right
            and 0 < top - e and top + e < 90 and top < bottom < 127
            and abs(bottom - 90) <= e):
        return None
    _, (hlo, hhi), _ = dimensions
    f = Q(160)
    q = 90 - top
    lo, hi = f * hlo / (q + e), f * hhi / (q - e)
    al, au = (left - 80 - e) / f, (left - 80 + e) / f
    bl, bu = (right - 80 - e) / f, (right - 80 + e) / f
    return lo, hi, al, au, bl, bu


def upright_box_interval_support(
    box: tuple[int, int, int, int],
    dimensions: tuple[tuple[Q, Q], tuple[Q, Q], tuple[Q, Q]],
    *, pixel_error: Q = Q(1, 2),
) -> UprightSupport | None:
    """Outer relaxation for independently bounded dimensions and pixel extrema.

    Same camera and upright/aligned/full-silhouette hypotheses as the point
    version. Error includes quantization. Bounds must be supplied externally;
    None means unsupported or inconsistent, not a physical negative. This
    relaxation need not be tight or prove a feasible joint state.
    """
    geometry = _upright_interval_geometry(box, dimensions, pixel_error)
    if geometry is None:
        return None
    lo, hi, al, au, bl, bu = geometry
    (wlo, whi), _, (dlo, dhi) = dimensions
    xlo_half, xhi_half = wlo / 2, whi / 2
    lower = ((al, xlo_half + al * dlo), (bl, -xhi_half))
    upper = ((au, xhi_half + au * dhi), (bu, -xlo_half))
    # Relax shared dimensions independently in each line. All slopes are
    # positive; each lower/upper pair restricts the same near-depth interval.
    bounds = _line_support(lower, upper, lo, hi)
    if bounds is None:
        return None
    xlo, xhi, lo, hi = bounds
    # The observed left/right ratios also bound the full lateral extent
    # directly, so intersect these bounds with the center-plus-width envelope.
    base_x = (max(xlo - xhi_half, al * (lo + dlo)), min(xhi + xhi_half, bu * hi))
    return UprightSupport((xlo, xhi), (lo + dlo / 2, hi + dhi / 2),
                          base_x, (lo, hi + dhi))


def upright_box_coupled_support(
    box: tuple[int, int, int, int],
    dimensions: tuple[tuple[Q, Q], tuple[Q, Q], tuple[Q, Q]],
    *, pixel_error: Q = Q(1, 2),
) -> UprightSupport | None:
    """Tight coordinate bounds for the same ideal domain as the relaxation.

    Use near/far depths N,F and lateral edges L,R. The projected extrema
    constrain L/F and R/N, while F-N and R-L share dimension intervals.
    Exact positive-slope envelopes eliminate L,R and then F. These are
    coordinate extrema, not a Cartesian product of feasible physical poses.
    The external upright/aligned, camera and complete-silhouette hypotheses
    are not established by this calculation.
    """
    geometry = _upright_interval_geometry(box, dimensions, pixel_error)
    if geometry is None:
        return None
    lo, hi, al, au, bl, bu = geometry
    (wlo, whi), _, (dlo, dhi) = dimensions
    # Feasibility of R-L in [wlo,whi] is equivalent to the two cross
    # inequalities bl*N-au*F <= whi and bu*N-al*F >= wlo.
    lower = ((Q(1), dlo), (bl / au, -whi / au))
    upper = ((Q(1), dhi), (bu / al, -wlo / al))
    bounds = _line_support(lower, upper, lo, hi)
    if bounds is None:
        return None
    flo, fhi, nlo, nhi = bounds
    # All edge extrema are monotone in N,F. The componentwise depth
    # extrema are jointly feasible, as are the paired lower/upper edges.
    llo, rlo = max(al * flo, bl * nlo - whi), max(bl * nlo, al * flo + wlo)
    lhi, rhi = min(au * fhi, bu * nhi - wlo), min(bu * nhi, au * fhi + whi)
    return UprightSupport(((llo + rlo) / 2, (lhi + rhi) / 2),
                          ((nlo + flo) / 2, (nhi + fhi) / 2),
                          (llo, rhi), (nlo, fhi))


def upright_support_side(support: UprightSupport) -> str:
    """Certify only strict sides of the finite fixture gate; otherwise ambiguous."""
    near, far = support.base_depth
    lo, hi = GATE_DEPTH
    if far < lo or near > hi:
        return "outside_depth"
    if lo <= near <= far <= hi:
        if support.base_x[1] < GATE_X:
            return "left"
        if support.base_x[0] > GATE_X:
            return "right"
    return "ambiguous"
