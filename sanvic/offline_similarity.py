"""Bounded offline similarity consensus; never evidence of physical identity."""

from dataclasses import dataclass
from itertools import chain, combinations
from math import hypot

import numpy as np


@dataclass(frozen=True, slots=True)
class SimilarityFit:
    matrix: np.ndarray | None
    inliers: tuple[int, ...]
    reason: str
    rms_px: float | None = None
    max_residual_px: float | None = None


def _fit(x: np.ndarray, y: np.ndarray) -> np.ndarray | None:
    pair = (type(x) is np.ndarray and x.shape == (2, 2)
            and type(y) is np.ndarray and y.shape == (2, 2)
            and x.dtype == y.dtype == np.dtype(float))
    if pair:
        # Same NumPy reduction and in-place division as mean, with known count.
        xm, ym = x.sum(axis=0), y.sum(axis=0)
        xm /= 2
        ym /= 2
    else:
        xm, ym = x.mean(axis=0), y.mean(axis=0)
    u, v = x - xm, y - ym
    sum_values = np.ndarray.sum if pair else np.sum
    denom = float(sum_values(u * u))
    if denom < 1e-8:
        return None
    a = float(sum_values(u * v)) / denom
    b = float(sum_values(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])) / denom
    if not .25 <= hypot(a, b) <= 4:
        return None
    linear = np.array([[a, -b], [b, a]])
    translation = ym - linear @ xm
    if pair:
        return np.array([[a, -b, translation[0]], [b, a, translation[1]]])
    return np.column_stack((linear, translation))


def _errors(x: np.ndarray, y: np.ndarray, m: np.ndarray) -> np.ndarray:
    return np.linalg.norm(x @ m[:, :2].T + m[:, 2] - y, axis=1)


def _has_duplicate_points(points: np.ndarray) -> bool:
    # The validated float64 rows are finite, and there are at most 16.
    # Python float tuples compare signed zeros equally, just like np.unique.
    if type(points) is np.ndarray and points.dtype == np.dtype(float):
        return len(set(map(tuple, points.tolist()))) != len(points)
    return len(np.unique(points, axis=0)) != len(points)


def fit_similarity(source: np.ndarray, target: np.ndarray, *, tolerance_px: float,
                   min_span_px: float, robust: bool = True) -> SimilarityFit:
    """Fit 2D translation, rotation and uniform scale to paired visual points.

    At most 16 points, 120 pair hypotheses. Strict majority and >=3 inliers;
    ties between distinct maximum-support sets abstain. Residuals are fit
    diagnostics, not calibrated uncertainty. Missing pairs must not be filled
    with predictions. No identity, occupancy, or continuity assertion.
    """
    if (not isinstance(source, np.ndarray) or not isinstance(target, np.ndarray)
            or source.ndim != 2 or source.shape != target.shape or source.shape[1] != 2
            or not 0 <= len(source) <= 16 or source.dtype.kind not in 'fiu'
            or target.dtype.kind not in 'fiu' or not np.isfinite(source).all()
            or not np.isfinite(target).all() or np.any(np.abs(source.astype(float)) > 1e6)
            or np.any(np.abs(target.astype(float)) > 1e6)
            or type(tolerance_px) not in (int, float) or not 0 < tolerance_px <= 32
            or type(min_span_px) not in (int, float) or not 0 < min_span_px <= 1000
            or type(robust) is not bool):
        raise ValueError('Invalid similarity inputs')
    x, y = source.astype(float), target.astype(float)
    n = len(x)
    if n < 3:
        return SimilarityFit(None, (), 'insufficient_support')
    if _has_duplicate_points(x) or _has_duplicate_points(y):
        return SimilarityFit(None, (), 'duplicate_points')
    pairs = ((i, j) for i, j in combinations(range(n), 2)
             if np.linalg.norm(x[i] - x[j]) >= min_span_px)
    first = next(pairs, None)
    if first is None:
        return SimilarityFit(None, (), 'insufficient_span')
    if robust:
        best: tuple[int, ...] = ()
        ambiguous = False
        size = 0
        eligible: list[tuple[int, int]] = []
        for i, j in chain((first,), pairs):
            eligible.append((i, j))
            m = _fit(x[[i, j]], y[[i, j]])
            if m is None:
                continue
            ids = tuple(int(k) for k in np.flatnonzero(_errors(x, y, m) <= tolerance_px))
            if len(ids) > size:
                best, size = ids, len(ids)
                ambiguous = False
            elif len(ids) == size and ids != best:
                ambiguous = True
            if size == n:
                break  # Full support is unique; later pairs cannot improve it.
        if size < 3 or size * 2 <= n:
            return SimilarityFit(None, (), 'insufficient_consensus')
        if ambiguous:
            return SimilarityFit(None, (), 'ambiguous_consensus')
        ids = best
    else:
        ids = tuple(range(n))
    if robust and len(ids) != n and not any(i in ids and j in ids for i, j in eligible):
        return SimilarityFit(None, (), 'insufficient_span')
    selected = list(ids)
    xs, ys = x[selected], y[selected]
    m = _fit(xs, ys)
    if m is None:
        return SimilarityFit(None, (), 'degenerate_fit')
    errors = _errors(xs, ys, m)
    if robust and float(errors.max()) > tolerance_px:
        return SimilarityFit(None, (), 'refit_mismatch')
    m.setflags(write=False)
    return SimilarityFit(m, ids, 'visual_fit', float(np.sqrt(np.mean(errors**2))), float(errors.max()))
