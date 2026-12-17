"""Bounded visual hypotheses from fragmented Canny rims; never physical support."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from math import cos, sin

import cv2
import numpy as np

from .offline_base_rim import RimEllipse, _parameters, fit_rim_points

_MAX_EDGE = 8192
_MAX_ARCS = 24
_MAX_POINTS = 64
_MAX_CANDIDATES = 8


@dataclass(frozen=True, slots=True)
class FragmentCandidate:
    ellipse: RimEllipse
    fragments: tuple[int, ...]
    # Conditioning of the observed conic system; not covariance or error bound.
    conditioning: float
    # (inliers, observed chain pixels), in the same order as fragments.
    fragment_support: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class FragmentResult:
    candidates: tuple[FragmentCandidate, ...]
    reason: str
    edge_pixels: int
    chains: int
    eligible: int
    seed_fits: int


def _chains(edge: np.ndarray) -> Iterator[list[int]]:
    """Partition pixel links at branches, removing redundant diagonal links."""
    _, w = edge.shape
    nodes = np.flatnonzero(edge)
    graph: dict[int, list[int]] = {i: [] for i in nodes.tolist()}
    # Batch neighbour admission by direction. A false halo prevents row wrap;
    # the fixed direction order preserves graph traversal and chain identity.
    padded = np.pad(edge != 0, 1)
    y, x = np.divmod(nodes, w)
    y, x = y+1, x+1
    for dy, dx in ((-1, 0), (0, -1), (0, 1), (1, 0),
                   (-1, -1), (-1, 1), (1, -1), (1, 1)):
        valid = padded[y+dy, x+dx]
        if dy and dx:
            valid &= ~(padded[y+dy, x] | padded[y, x+dx])
        offset = dy*w+dx
        for i in nodes[valid].tolist():
            graph[i].append(i+offset)
    seen = set()

    def link(a: int, b: int) -> tuple[int, int]:
        return (a, b) if a < b else (b, a)

    def walk(a: int, b: int) -> list[int]:
        path = [a]
        prev, cur = a, b
        seen.add(link(a, b))
        while True:
            path.append(cur)
            if cur == a or len(graph[cur]) != 2:
                break
            nxt = next(v for v in graph[cur] if v != prev)
            k = link(cur, nxt)
            if k in seen:
                break
            seen.add(k)
            prev, cur = cur, nxt
        return path

    # Non-degree-two nodes first; second pass covers isolated cycles.
    for cycles in (False, True):
        for a, adj in graph.items():
            if not cycles and len(adj) == 2:
                continue
            for b in adj:
                if link(a, b) not in seen:
                    yield walk(a, b)


def _condition(points: np.ndarray) -> float:
    centered = points-points.mean(axis=0)
    scale = np.sqrt(np.mean(np.sum(centered**2, axis=1)))
    if scale == 0:
        return 0.
    x, y = (centered/scale).T
    design = np.column_stack((x*x, x*y, y*y, x, y, np.ones_like(x)))
    singular = np.linalg.svd(design, compute_uv=False)
    # A true conic has a null direction. Test the next singular value, not that null.
    return float(singular[-2]/singular[0])


def _errors(points: np.ndarray, center: np.ndarray, axes: tuple[float, float],
            theta: float) -> tuple[np.ndarray, np.ndarray]:
    c, s = cos(theta), sin(theta)
    q = (points-center) @ np.array(((c, -s), (s, c)))
    norm = np.linalg.norm(q, axis=1)
    unit = np.hypot(q[:, 0]/axes[0], q[:, 1]/axes[1])
    errors = np.full(len(points), np.inf)
    np.divide(norm, unit, out=errors, where=unit > 0)
    errors = np.abs(norm-errors)
    angles = np.mod(np.arctan2(q[:, 1]/axes[1], q[:, 0]/axes[0]), 2*np.pi)
    return errors, angles


def _compatible(points: np.ndarray, center: np.ndarray, axes: tuple[float, float],
                theta: float, residual: float) -> bool:
    errors, _ = _errors(points, center, axes, theta)
    # A whole chain must support the seed, rather than letting a long chain hide
    # an incompatible short chain in the global trimming allowance.
    return int(np.count_nonzero(errors <= residual))*10 >= 9*len(points)


def _seed(points: np.ndarray, min_axis: float, max_axis: float, residual: float
          ) -> tuple[np.ndarray, tuple[float, float], float] | None:
    condition = _condition(points)
    if condition < .005:
        return None
    origin = points.mean(axis=0)
    try:
        (x, y), (wa, wb), angle = cv2.fitEllipse((points-origin).astype(np.float32))
    except cv2.error:
        return None
    center = np.array((x, y))+origin
    axes = wa/2, wb/2
    theta = np.deg2rad(angle)
    if (not np.isfinite((*center, *axes, theta)).all()
            or not min_axis <= min(axes) <= max(axes) <= max_axis
            or max(axes) > 5*min(axes)):
        return None
    errors, angles = _errors(points, center, axes, theta)
    bins = np.unique(np.minimum((angles[errors <= residual]*16/(2*np.pi)).astype(int), 15))
    # Only a proposal: final candidate still needs the existing 12/16 sectors.
    if len(bins) < 8:
        return None
    return center, axes, theta


def locate_fragmented_rims(gray: np.ndarray, roi: tuple[int, int, int, int], *,
                           canny: tuple[int, int] = (60, 120), min_axis_px: float = 6.,
                           max_axis_px: float = 128., residual_px: float = 1.5) -> FragmentResult:
    """Return all bounded compatible visual rim groups, without a selected rim.

    Single/pair seeds may associate other arcs, but never fill missing pixels.
    The final fit reuses the established fitter and its unchanged coverage gate.
    Excess work/candidates is an explicit abstention, not silent truncation.
    """
    _parameters(min_axis_px, max_axis_px, residual_px)
    if (type(gray) is not np.ndarray or gray.dtype != np.uint8 or gray.ndim != 2
            or min(gray.shape) < 8 or max(gray.shape) > 8192
            or type(roi) is not tuple or len(roi) != 4
            or any(type(v) is not int for v in roi)
            or not 0 <= roi[0] < roi[2] <= gray.shape[1]
            or not 0 <= roi[1] < roi[3] <= gray.shape[0]
            or not 8 <= roi[2]-roi[0] <= 256 or not 8 <= roi[3]-roi[1] <= 256
            or type(canny) is not tuple or len(canny) != 2
            or any(type(v) is not int for v in canny)
            or not 1 <= canny[0] < canny[1] <= 255):
        raise ValueError('Invalid local fragmented rim profile')
    x0, y0, x1, y1 = roi
    edge = cv2.Canny(gray[y0:y1, x0:x1], *canny, L2gradient=True)
    return _group_edges(edge, roi, min_axis_px, max_axis_px, residual_px)


def _group_edges(edge: np.ndarray, roi: tuple[int, int, int, int],
                 min_axis_px: float, max_axis_px: float, residual_px: float) -> FragmentResult:
    x0, y0, x1, y1 = roi
    pixels = cv2.countNonZero(edge)
    if pixels > _MAX_EDGE:
        return FragmentResult((), 'edge_limit', pixels, 0, 0, 0)
    arcs = []
    samples = []
    count = 0
    for path in _chains(edge):
        count += 1
        if len(path) < 20:
            continue
        iy, ix = np.divmod(path, edge.shape[1])
        p = np.column_stack((ix+x0, iy+y0)).astype(np.float64)
        # Reject nearly linear chains (ruler, crop or scene edges), with an
        # absolute pixel-scale guard so quantization is not curvature evidence.
        spread = np.linalg.svd(p-p.mean(axis=0), compute_uv=False)/np.sqrt(len(p))
        if spread[0] < 6 or spread[1] < 1:
            continue
        arcs.append(p)
        samples.append(p[np.linspace(0, len(p)-1, min(len(p), _MAX_POINTS), dtype=int)])
        if len(arcs) > _MAX_ARCS:
            return FragmentResult((), 'fragment_limit', pixels, count, len(arcs), 0)
    candidates = []
    seen = set()
    seed_fits = 0
    for n in (1, 2):
        for ids in combinations(range(len(arcs)), n):
            points = np.concatenate([samples[i] for i in ids])
            # No compatible ellipse can have a chord longer than its diameter.
            if np.max(np.ptp(points, axis=0)) > 2*max_axis_px:
                continue
            seed_fits += 1
            seed = _seed(points, min_axis_px, max_axis_px, residual_px)
            if seed is None or not all(_compatible(arcs[i], *seed, residual_px) for i in ids):
                continue
            group = tuple(i for i, p in enumerate(arcs) if _compatible(p, *seed, residual_px))
            if group in seen:
                continue
            seen.add(group)
            # Final support remains <=512, and all associations are retained.
            cap = min(_MAX_POINTS, 512//len(group))
            joined = np.concatenate([samples[i][np.linspace(0, len(samples[i])-1,
                min(cap, len(samples[i])), dtype=int)] for i in group])
            condition = _condition(joined)
            if condition < .005:
                continue
            try:
                ellipse = fit_rim_points(joined, min_axis_px=min_axis_px,
                                         max_axis_px=max_axis_px, residual_px=residual_px)
            except cv2.error:
                continue
            if ellipse is None:
                continue
            bounds = ellipse.image_envelope()
            if bounds[0] <= x0 or bounds[1] <= y0 or bounds[2] >= x1-1 or bounds[3] >= y1-1:
                continue
            fitted = np.array(ellipse.center), ellipse.axes, ellipse.angle_rad
            support = tuple((int(np.count_nonzero(_errors(arcs[i], *fitted)[0] <= residual_px)),
                             len(arcs[i])) for i in group)
            if any(inliers*10 < total*9 for inliers, total in support):
                continue
            candidates.append(FragmentCandidate(ellipse, group, condition, support))
            if len(candidates) > _MAX_CANDIDATES:
                return FragmentResult((), 'candidate_limit', pixels, count, len(arcs), seed_fits)
    reason = ('ambiguous_rims' if len(candidates) > 1 else 'visual_hypothesis'
              if candidates else 'insufficient_rim')
    return FragmentResult(tuple(candidates), reason, pixels, count, len(arcs), seed_fits)
