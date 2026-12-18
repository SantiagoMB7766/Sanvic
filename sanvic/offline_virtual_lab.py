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
