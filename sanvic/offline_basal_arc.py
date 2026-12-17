"""Bounded visual hypothesis for a visible lower bottle arc; not contact."""

from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np


_ANGLES = np.linspace(np.pi / 9, 8 * np.pi / 9, 11)
_COS, _SIN = np.cos(_ANGLES), np.sin(_ANGLES)
_SHAPES = tuple((a, b) for a in (.55, .675, .8) for b in (.18, .26, .34))


@dataclass(frozen=True, slots=True)
class BasalArc:
    center: tuple[int, int]
    axes: tuple[float, float]
    sectors: int


@dataclass(frozen=True, slots=True)
class BasalArcResult:
    arc: BasalArc | None
    reason: str
    score: float | None = None
    separation: float | None = None


def locate_basal_arc(
    gray: np.ndarray, label_center: tuple[float, float], label_width: float,
) -> BasalArcResult:
    """Search nine lower arcs near an externally located elevated label.

    This is image geometry only. The lower arc need not be the support rim;
    score and separation are not uncertainty bounds. The competitor guard
    checks distant centres, not uniqueness of axes at the same centre.
    Caller must independently verify visibility, association and continuity.
    A lost visual track must not be replaced with a predicted label.
    """
    if (type(gray) is not np.ndarray or gray.ndim != 2 or gray.dtype != np.uint8
            or not 2 <= min(gray.shape) <= max(gray.shape) <= 8192):
        raise ValueError('Expected bounded uint8 grayscale image')
    if (type(label_center) is not tuple or len(label_center) != 2
            or any(type(v) not in (int, float) or not isfinite(v) for v in label_center)
            or type(label_width) not in (int, float) or not isfinite(label_width)
            or not 8 <= label_width <= 128):
        raise ValueError('Invalid visual label geometry')
    h, w = gray.shape
    cx, cy = label_center
    if not (0 <= cx <= w-1 and 0 <= cy <= h-1):
        return BasalArcResult(None, 'label_outside_image')
    width = label_width
    x0, x1 = max(0, round(cx-.7*width)), min(w-1, round(cx+.7*width))
    y0, y1 = max(0, round(cy+.12*width)), min(h-1, round(cy+.85*width))
    if x0 > x1 or y0 > y1:
        return BasalArcResult(None, 'empty_search')
    xs, ys = np.arange(x0, x1+1), np.arange(y0, y1+1)
    xx, yy = np.meshgrid(xs, ys)
    rh, rw = xx.shape
    specs = []
    for ax, ay in _SHAPES:
        rx, ry = ax*width, ay*width
        dx, dy = rx*_COS, ry*_SIN
        nx, ny = _COS/rx, _SIN/ry
        length = np.hypot(nx, ny)
        nx, ny = nx/length, ny/length
        ox, oy = np.rint(dx+3*nx).astype(int), np.rint(dy+3*ny).astype(int)
        ix, iy = np.rint(dx-3*nx).astype(int), np.rint(dy-3*ny).astype(int)
        bx = (min(ox.min(), ix.min()), max(ox.max(), ix.max()))
        by = (min(oy.min(), iy.min()), max(oy.max(), iy.max()))
        specs.append((rx, ry, ox, oy, ix, iy, bx, by))

    # Include a one-pixel blur halo, then retain only the necessary rectangle.
    # Padding is never evidence: candidates with any outside sample are vetoed.
    left = x0+min(s[6][0] for s in specs)
    right = x1+max(s[6][1] for s in specs)
    top = y0+min(s[7][0] for s in specs)
    bottom = y1+max(s[7][1] for s in specs)
    l, r, t, b = max(0, left), min(w-1, right), max(0, top), min(h-1, bottom)
    if l > r or t > b:
        return BasalArcResult(None, 'insufficient_arc')
    hl, hr, ht, hb = max(0, l-1), min(w-1, r+1), max(0, t-1), min(h-1, b+1)
    crop = cv2.GaussianBlur(gray[ht:hb+1, hl:hr+1], (3, 3), 0)
    im = np.pad(crop[t-ht:b-ht+1, l-hl:r-hl+1].astype(np.int16),
                ((t-top, bottom-b), (l-left, right-r)))
    sy, sx = y0-top, x0-left
    scores = np.empty((len(specs), rh, rw), np.float32)
    counts = np.empty((len(specs), rh, rw), np.uint8)
    for k, (_, _, ox, oy, ix, iy, bx, by) in enumerate(specs):
        s, c = scores[k], counts[k]
        s.fill(0)
        c.fill(0)
        for a, j, d, z in zip(ox, oy, ix, iy, strict=True):
            v = (im[sy+j:sy+j+rh, sx+a:sx+a+rw]
                 - im[sy+z:sy+z+rh, sx+d:sx+d+rw])
            s += np.clip(v, -40, 40)
            c += v >= 8
        s /= len(_ANGLES)
        valid = ((xx+bx[0] >= 0) & (xx+bx[1] < w)
                 & (yy+by[0] >= 0) & (yy+by[1] < h) & (c >= 8))
        s[~valid] = -np.inf
    if not np.isfinite(scores).any():
        return BasalArcResult(None, 'insufficient_arc')
    k, y, x = np.unravel_index(scores.argmax(), scores.shape)
    score = float(scores[k, y, x])
    center = int(xs[x]), int(ys[y])
    mask = (xx-center[0])**2+(yy-center[1])**2 > 12**2
    runner = float(np.max(scores[:, mask])) if mask.any() else -np.inf
    separation = score-runner if isfinite(runner) else None
    if score < 15:
        return BasalArcResult(None, 'weak_arc', score, separation)
    if separation is not None and separation < 5:
        return BasalArcResult(None, 'ambiguous_arc', score, separation)
    if x in (0, len(xs)-1) or y in (0, len(ys)-1):
        return BasalArcResult(None, 'search_edge', score, separation)
    arc = BasalArc(center, (specs[k][0], specs[k][1]), int(counts[k, y, x]))
    return BasalArcResult(arc, 'visual_arc', score, separation)
