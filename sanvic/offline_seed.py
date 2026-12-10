"""Bounded selection of a textured anchor within a verified inanimate object."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import ceil, hypot

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class Seed:
    box: tuple[int, int, int, int]
    texture: float
    gradient_score: float


def _sums(array: np.ndarray, size: int) -> np.ndarray:
    integral = cv2.integral(array, sdepth=cv2.CV_64F)
    return integral[size:, size:] - integral[:-size, size:] - integral[size:, :-size] + integral[:-size, :-size]


def _rank_candidates(indices: np.ndarray, score: np.ndarray, var: np.ndarray,
                     distance: np.ndarray) -> Iterator[np.intp]:
    """Linear best-first selection; sort only if the caller needs a fallback."""
    if not indices.size:
        return
    candidates = indices
    for values, extreme in ((score, np.max), (var, np.max), (distance, np.min)):
        if candidates.size == 1:
            break
        selected = values.ravel()[candidates]
        candidates = candidates[selected == extreme(selected)]
    first = candidates[0]
    yield first
    remaining = indices[indices != first]
    order = np.lexsort((remaining, distance.ravel()[remaining],
                        -var.ravel()[remaining], -score.ravel()[remaining]))
    yield from remaining[order]


def select_seed(frame: np.ndarray, roi: tuple[int, int, int, int], *,
                patch_size: int, radius: int, min_texture: float) -> Seed | None:
    """Rank square patches by the weaker eigenvalue of their gradient tensor.

    The entire ROI must be verified by the caller as visible object-only.
    No detector, identity or continuity guarantee. None means abstention.
    The tracker still performs its own independent initialization checks.
    """
    if (type(frame) is not np.ndarray or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3
            or type(roi) is not tuple or len(roi) != 4
            or any(type(v) is not int for v in roi)
            or type(patch_size) is not int or not 8 <= patch_size <= 64
            or type(radius) is not int or not 2 <= radius <= 32
            or type(min_texture) not in (int, float) or not .01 <= min_texture <= 1):
        raise ValueError("Invalid seed parameters")
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = roi
    if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h
            and x2-x1 <= 128 and y2-y1 <= 128):
        raise ValueError("Invalid or oversized object ROI")
    s = patch_size
    if min(x2-x1, y2-y1) < s:
        return None
    margin = (2*ceil(1.15*hypot(s, s)/2)+3)//2 + radius
    gray = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)/255
    # Float64 integral moments and tensor, on the (s-1)^2 inner differences
    # of each patch: no pixel outside the selected patch contributes.
    total = _sums(gray, s)
    squares = _sums(gray.astype(np.float64)**2, s)
    var = np.maximum(0., squares/(s*s) - (total/(s*s))**2)
    gx = np.diff(gray.astype(np.float64), axis=1)[:-1, :]
    gy = np.diff(gray.astype(np.float64), axis=0)[:, :-1]
    a, b, c = (_sums(z, s-1)/((s-1)**2) for z in (gx*gx, gx*gy, gy*gy))
    score = np.maximum(0., (a+c-np.hypot(a-c, 2*b))*.5)
    yy, xx = np.indices(var.shape)
    cx, cy = x1+xx+s//2, y1+yy+s//2
    valid = ((cx >= margin) & (cx < w-margin) & (cy >= margin) & (cy < h-margin)
             & (var >= min_texture**2) & (score > 0))
    # Deterministic order: tensor, then variance, then proximity to ROI center,
    # then row/column. Verify exact tracker-style std before returning.
    indices = np.flatnonzero(valid)
    distance = (2*cx-x1-x2)**2 + (2*cy-y1-y2)**2
    for i in _rank_candidates(indices, score, var, distance):
        y, x = divmod(int(i), var.shape[1])
        texture = float(gray[y:y+s, x:x+s].std())
        if texture >= min_texture:
            return Seed((x+x1, y+y1, x+x1+s, y+y1+s), texture, float(score[y, x]))
    return None
