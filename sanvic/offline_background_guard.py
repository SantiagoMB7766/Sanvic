"""Fixed-reference local registration. A veto, never a camera certificate."""

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .offline_similarity import fit_similarity

Point = tuple[int, int]
SIDE = 16
RADIUS = 6


@dataclass(frozen=True, slots=True)
class BackgroundCheck:
    reason: str
    offsets: tuple[Point, ...] = ()
    corner_shift_px: float | None = None

    @property
    def admitted(self) -> bool:
        return self.reason == "within_limit"


def _frame(gray: np.ndarray) -> None:
    if (type(gray) is not np.ndarray or gray.ndim != 2 or gray.dtype != np.uint8
            or min(gray.shape) < 84 or max(gray.shape) > 4096 or gray.size > 921600):
        raise ValueError("Invalid background grid")


def _refine(template: np.ndarray, observed: np.ndarray) -> np.ndarray | None:
    """Linearized translation on the interior with gain and offset nuisance terms."""
    center = template[1:-1, 1:-1]
    dx = (template[1:-1, :-2] - template[1:-1, 2:]) * .5
    dy = (template[:-2, 1:-1] - template[2:, 1:-1]) * .5
    design = np.stack((center, dx, dy, np.ones_like(center)), axis=-1).reshape(-1, 4)
    coeff, _, rank, singular = np.linalg.lstsq(
        design, observed[1:-1, 1:-1].ravel(), rcond=None)
    if rank != 4 or singular[-1] < singular[0] * 1e-4 or coeff[0] <= 0:
        return None
    delta = coeff[1:3] / coeff[0]
    if not np.isfinite(delta).all() or np.max(np.abs(delta)) > .5:
        return None
    return delta


def _match(template: np.ndarray, area: np.ndarray) -> tuple[Point, np.ndarray] | str:
    # Normalize each candidate separately. Low-contrast windows cannot win.
    windows = sliding_window_view(area.astype(float), (SIDE, SIDE))
    # The zero-mean template removes the window mean in the dot product.
    # Integer pixels and 256 samples keep both variance terms exact in float64.
    flat = np.ascontiguousarray(windows).reshape(-1, SIDE * SIDE)
    sums = flat.sum(axis=1)
    norms = np.sqrt(np.einsum("ij,ij->i", flat, flat) - sums*sums / (SIDE*SIDE))
    scores = flat @ template.ravel()
    valid = norms >= 8 * SIDE
    np.divide(scores, norms, out=scores, where=valid)
    scores[~valid] = -1
    best = int(scores.argmax())
    peak = float(scores.flat[best])
    if peak < .85:
        return "weak_background"
    scores.flat[best] = -1
    if peak - scores.max() < .08:
        return "ambiguous_background"
    y, x = divmod(best, windows.shape[1])
    offset = x - RADIUS, y - RADIUS
    if peak >= 1 - 1e-12:
        return offset, np.asarray(offset, dtype=float)
    delta = _refine(template, windows[y, x])
    if delta is None:
        return "uncertain_subpixel"
    return offset, np.asarray(offset) + delta


class BackgroundGuard:
    """Four manually selected background patches, always relative to frame zero."""

    def __init__(self, gray: np.ndarray, origins: tuple[Point, ...], *,
                 max_shift_px: float) -> None:
        _frame(gray)
        if (type(origins) is not tuple or len(origins) != 4
                or type(max_shift_px) not in (int, float) or not 0 <= max_shift_px <= 3):
            raise ValueError("Invalid background profile")
        h, w = gray.shape
        self._shape = gray.shape
        self._origins = origins
        self._limit = max_shift_px
        self._templates: list[np.ndarray] = []
        self._closed = False
        for i, point in enumerate(origins):
            if (type(point) is not tuple or len(point) != 2
                    or any(type(v) is not int for v in point)):
                raise ValueError("Invalid background origin")
            x, y = point
            for pos, size, far in ((x, w, i % 2), (y, h, i // 2)):
                if (pos < RADIUS or pos + SIDE + RADIUS > size
                        or (far and 3*pos < 2*size) or (not far and 3*(pos+SIDE) > size)):
                    raise ValueError("Expected one patch in each outer corner")
            patch = gray[y:y+SIDE, x:x+SIDE].astype(float)
            patch -= patch.mean()
            norm = np.linalg.norm(patch)
            if norm < 8 * SIDE:
                raise ValueError("Insufficient background contrast")
            self._templates.append(patch / norm)
        self._centers = np.asarray(origins, dtype=float) + (SIDE-1)/2
        self._corners = np.array(((0, 0), (0, h-1), (w-1, 0), (w-1, h-1)), float)
        if not self.check(gray).admitted:
            self.close()
            raise ValueError("Ambiguous initial background")

    def close(self) -> None:
        self._templates.clear()
        self._closed = True

    def check(self, gray: np.ndarray) -> BackgroundCheck:
        if self._closed:
            raise RuntimeError("Background guard closed")
        _frame(gray)
        if gray.shape != self._shape:
            raise ValueError("Background grid changed")
        offsets = []
        refined = []
        for (x, y), patch in zip(self._origins, self._templates, strict=True):
            offset = _match(patch, gray[y-RADIUS:y+SIDE+RADIUS, x-RADIUS:x+SIDE+RADIUS])
            if isinstance(offset, str):
                return BackgroundCheck(offset)
            offsets.append(offset[0])
            refined.append(offset[1])
        shifts = np.asarray(offsets, dtype=float)
        integer = self._decision(tuple(offsets), shifts)
        if not integer.admitted or np.array_equal(shifts, refined):
            return integer
        # The second fit may veto but cannot rescue a rejected integer fit.
        return self._decision(tuple(offsets), np.asarray(refined))

    def _decision(self, offsets: tuple[Point, ...], shifts: np.ndarray) -> BackgroundCheck:
        if np.all(shifts == shifts[0]):
            drift = float(np.linalg.norm(shifts[0]))
        else:
            fit = fit_similarity(self._centers, self._centers + shifts,
                                 tolerance_px=.75, min_span_px=16, robust=False)
            if fit.matrix is None or fit.max_residual_px > .75:
                return BackgroundCheck("inconsistent_background", tuple(offsets))
            moved = self._corners @ fit.matrix[:, :2].T + fit.matrix[:, 2]
            drift = float(np.linalg.norm(moved - self._corners, axis=1).max())
        ok = max(drift, np.linalg.norm(shifts, axis=1).max()) <= self._limit
        return BackgroundCheck("within_limit" if ok else "background_shift", tuple(offsets), drift)
