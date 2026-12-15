"""Bounded offline geometric hypotheses for one inanimate lab object."""

from dataclasses import dataclass
from math import ceil, hypot

import cv2
import numpy as np

from .offline_mask_moments import IntegralMoments, RectangularMask
from .offline_padded_correlation import padded_ccorr
from .temporal import MAX_NS, ObservationRef


@dataclass(frozen=True, slots=True)
class GeometricCandidate:
    ref: ObservationRef
    center: tuple[int, int] | None
    reason: str
    error: float | None = None
    separation: float | None = None


@dataclass(frozen=True, slots=True)
class _Variant:
    mask: np.ndarray
    centered: np.ndarray
    count: float
    energy: float


def _shape(frame: np.ndarray) -> tuple[int, int]:
    if (type(frame) is not np.ndarray or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3 or min(frame.shape[:2]) < 1):
        raise ValueError("Expected uint8 BGR frame")
    return frame.shape[:2]


def _variant(patch: np.ndarray, side: int, angle: int, scale: float,
             min_texture: float) -> _Variant | None:
    h, w = patch.shape
    matrix = cv2.getRotationMatrix2D((w//2, h//2), angle, scale)
    matrix[:, 2] += (side//2-w//2, side//2-h//2)
    support = cv2.warpAffine(np.ones_like(patch), matrix, (side, side))
    mask = (support >= .999).astype(np.float32)
    count = float(mask.sum())
    if count < 16:
        return None
    pixels = cv2.warpAffine(patch, matrix, (side, side))
    mean = float((pixels*mask).sum()) / count
    centered = (pixels-mean)*mask
    energy = float(np.sum(centered*centered))
    if energy < count*min_texture**2:
        return None
    return _Variant(mask, centered, count, energy)


class OfflineGeometricAssociation:
    """Fixed bank of at most nine masked templates; returns an anchor, not identity.

    No adaptation, recovery, cross-frame interpolation or integration with events.
    Caller must provide a trusted object-only patch and flag known invalid scenes.
    """

    def __init__(self, ref: ObservationRef, frame: np.ndarray,
                 box: tuple[int, int, int, int], *, radius: int,
                 distinct_radius: int, max_error: float, min_separation: float,
                 min_texture: float, max_gap_ns: int,
                 use_integral_moments: bool = False,
                 use_padded_correlation: bool = False) -> None:
        h, w = _shape(frame)
        if (type(use_integral_moments) is not bool
                or type(use_padded_correlation) is not bool
                or type(ref) is not ObservationRef or type(radius) is not int
                or not 2 <= radius <= 32 or type(distinct_radius) is not int
                or not 0 <= distinct_radius < radius
                or any(type(v) not in (int, float) or not 0 < v <= 1
                       for v in (max_error, min_separation, min_texture))
                or min_texture < .01
                or type(max_gap_ns) is not int or not 0 < max_gap_ns <= MAX_NS
                or type(box) is not tuple or len(box) != 4
                or any(type(v) is not int for v in box)):
            raise ValueError("Invalid geometric parameters")
        x1, y1, x2, y2 = box
        if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h
                and 8 <= x2-x1 <= 64 and 8 <= y2-y1 <= 64):
            raise ValueError("Invalid initial rectangle")
        side = 2*ceil(1.15*hypot(x2-x1, y2-y1)/2)+3
        if side > 111:
            raise ValueError("Template support too large")
        center = (x1+(x2-x1)//2, y1+(y2-y1)//2)
        self._side, self._radius, self._shape = side, radius, (h, w)
        if not self._inside(center):
            raise ValueError("Initial rectangle lacks search support")
        patch = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)/255
        if float(patch.std()) < min_texture:
            raise ValueError("Insufficient initial texture")
        self._bank = tuple(v for angle in (0, -15, 15) for scale in (1., .85, 1.15)
                           if (v := _variant(patch, side, angle, scale, min_texture)) is not None)
        if not self._bank:
            raise ValueError("Insufficient variant texture")
        supports: list[RectangularMask | None] = []
        for variant in self._bank:
            support = None
            if use_integral_moments:
                try:
                    support = RectangularMask(variant.mask.astype(bool))
                except ValueError:
                    pass  # Keep the reference path for unsupported mask shapes.
            supports.append(support)
        self._supports = tuple(supports)
        self._use_padding = use_padded_correlation
        self._center, self._previous = center, ref
        self._distinct, self._error = distinct_radius, max_error
        self._separation, self._texture, self._gap = min_separation, min_texture, max_gap_ns

    def _correlate(self, region: np.ndarray, template: np.ndarray) -> np.ndarray:
        if self._use_padding:
            return padded_ccorr(region, template)
        return cv2.matchTemplate(region, template, cv2.TM_CCORR)

    def _inside(self, center: tuple[int, int]) -> bool:
        x, y = center
        h, w = self._shape
        margin = self._side//2 + self._radius
        return margin <= x < w-margin and margin <= y < h-margin

    def close(self) -> None:
        self._bank = ()
        self._supports = ()

    def _lose(self, ref: ObservationRef, reason: str) -> GeometricCandidate:
        self.close()
        return GeometricCandidate(ref, None, reason)

    def update(self, ref: ObservationRef, frame: np.ndarray, *, scene_valid: bool) -> GeometricCandidate:
        if not self._bank:
            raise RuntimeError("New trusted initialization required")
        if type(ref) is not ObservationRef or type(scene_valid) is not bool:
            self.close()
            raise ValueError("Invalid observation")
        prev = self._previous
        if (ref.session_id != prev.session_id or ref.frame_index <= prev.frame_index
                or ref.timestamp_ns < prev.timestamp_ns):
            self.close()
            raise ValueError("New session required")
        if ref.frame_index != prev.frame_index+1 or not 0 < ref.timestamp_ns-prev.timestamp_ns <= self._gap:
            return self._lose(ref, "missing_or_unordered_observation")
        if not scene_valid:
            return self._lose(ref, "unknown_scene")
        try:
            shape = _shape(frame)
        except ValueError:
            self.close()
            raise
        if shape != self._shape:
            return self._lose(ref, "geometry_changed")
        if not self._inside(self._center):
            return self._lose(ref, "search_outside_frame")
        r = self._radius
        x, y = self._center
        m = self._side//2+r
        try:
            region = cv2.cvtColor(frame[y-m:y+m+1, x-m:x+m+1], cv2.COLOR_BGR2GRAY).astype(np.float32)
            region /= 255
            moments = IntegralMoments(region) if any(s is not None for s in self._supports) else None
            squared = region*region if any(s is None for s in self._supports) else None
            best = np.full((2*r+1, 2*r+1), np.inf, dtype=np.float32)
            for v, support in zip(self._bank, self._supports, strict=True):
                if support is None:
                    total = self._correlate(region, v.mask)
                    variance = self._correlate(squared, v.mask)
                    # These correlation surfaces are private, so their storage
                    # can be reused without changing the order or dtype of operations.
                    total *= total
                    total /= v.count
                    variance -= total
                else:
                    assert moments is not None
                    total, square = moments.moments(support)
                    total *= total
                    total /= v.count
                    square -= total
                    variance = square.astype(np.float32)
                    del square
                numerator = self._correlate(region, v.centered)
                if not all(np.isfinite(a).all() for a in (variance, numerator)):
                    return self._lose(ref, "invalid_match_surface")
                valid = variance >= v.count*self._texture**2
                np.maximum(variance, v.count*self._texture**2, out=variance)
                variance *= v.energy
                np.sqrt(variance, out=variance)
                numerator /= variance
                if not np.isfinite(numerator).all():
                    return self._lose(ref, "invalid_match_surface")
                np.clip(numerator, -1, 1, out=numerator)
                np.subtract(1, numerator, out=numerator)
                numerator *= .5
                numerator[~valid] = np.inf
                np.minimum(best, numerator, out=best)
        except (cv2.error, ValueError):
            self.close()
            raise
        error, _, (dx, dy), _ = cv2.minMaxLoc(best)
        if not np.isfinite(error) or error > self._error:
            return self._lose(ref, "appearance_mismatch")
        if dx in (0, 2*r) or dy in (0, 2*r):
            return self._lose(ref, "search_edge")
        k = self._distinct
        best[max(0, dy-k):dy+k+1, max(0, dx-k):dx+k+1] = np.inf
        rival = float(best.min())
        separation = rival-error
        if not np.isfinite(separation) or separation < self._separation:
            return self._lose(ref, "ambiguous_match")
        self._center, self._previous = (x+dx-r, y+dy-r), ref
        return GeometricCandidate(ref, self._center, "visual_candidate", error, separation)
