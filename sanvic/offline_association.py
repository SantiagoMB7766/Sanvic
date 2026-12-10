"""Bounded offline template association for one inanimate lab object.

Similarity is an experimental geometric hypothesis, not verified identity.
No people, detector, runtime, events, persistence or automatic re-acquisition.
"""

from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np

from .temporal import MAX_NS, ObservationRef

Box = tuple[int, int, int, int]
MAX_TEMPLATE_SIDE = 128
MAX_RADIUS = 64


@dataclass(frozen=True, slots=True)
class AssociationCandidate:
    ref: ObservationRef
    box: Box | None
    reason: str
    error: float | None = None
    separation: float | None = None


def _frame_shape(frame: np.ndarray) -> tuple[int, int]:
    if (type(frame) is not np.ndarray or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3
            or min(frame.shape[:2]) < 1):
        raise ValueError("Expected uint8 BGR frame")
    return frame.shape[:2]


def _gray_region(frame: np.ndarray, box: Box) -> np.ndarray:
    x1, y1, x2, y2 = box
    return cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)


def _fraction(value: float) -> bool:
    return type(value) in (float, int) and 0 < value <= 1


class OfflineTemplateAssociation:
    """Fixed-template search over actual consecutive frames, bounded ROI.

    The caller provides an initially trusted rectangle around an inanimate
    object and flags known invalid conditions (occlusion, moved camera, etc).
    A match does NOT certify same-object continuity or exclude lookalikes
    outside the local search. No template adaptation or automatic recovery.
    """

    def __init__(
        self, ref: ObservationRef, frame: np.ndarray, box: Box, *,
        radius: int, distinct_radius: int, max_error: float,
        min_separation: float, min_texture: float, max_gap_ns: int,
    ) -> None:
        if type(ref) is not ObservationRef:
            raise ValueError("Invalid initial observation")
        h, w = _frame_shape(frame)
        if (
            type(radius) is not int or not 2 <= radius <= MAX_RADIUS
            or type(distinct_radius) is not int or not 0 <= distinct_radius < radius
            or not _fraction(max_error) or not _fraction(min_separation)
            or not _fraction(min_texture)
            or type(max_gap_ns) is not int or not 0 < max_gap_ns <= MAX_NS
            or type(box) is not tuple or len(box) != 4
            or any(type(v) is not int for v in box)
        ):
            raise ValueError("Invalid association parameters")
        x1, y1, x2, y2 = box
        if not (radius <= x1 < x2 <= w-radius and radius <= y1 < y2 <= h-radius
                and 8 <= x2-x1 <= MAX_TEMPLATE_SIDE
                and 8 <= y2-y1 <= MAX_TEMPLATE_SIDE):
            raise ValueError("Initial rectangle lacks bounded search support")
        template = _gray_region(frame, box)
        if float(template.std()) / 255 < min_texture:
            raise ValueError("Insufficient initial texture")
        self._template: np.ndarray | None = template
        self._shape = h, w
        self._box = box
        self._previous = ref
        self._radius = radius
        self._distinct_radius = distinct_radius
        self._max_error = max_error
        self._min_separation = min_separation
        self._max_gap_ns = max_gap_ns
        self._min_texture = min_texture

    def _raw_match(self, region: np.ndarray, template: np.ndarray) -> np.ndarray:
        return cv2.matchTemplate(region, template, cv2.TM_SQDIFF)

    def _normalize_scores(self, scores: np.ndarray, template: np.ndarray) -> None:
        # Normalized squared error, with tiny negative native rounding clipped.
        scale = template.size * 255**2
        scores /= scale
        np.maximum(scores, 0, out=scores)

    def _candidate_has_texture(self, region: np.ndarray, dx: int, dy: int,
                               template: np.ndarray) -> bool:
        return True

    def close(self) -> None:
        self._template = None

    def _lose(self, ref: ObservationRef, reason: str) -> AssociationCandidate:
        self.close()
        return AssociationCandidate(ref, None, reason)

    def update(
        self, ref: ObservationRef, frame: np.ndarray, *, scene_valid: bool,
    ) -> AssociationCandidate:
        template = self._template
        if template is None:
            raise RuntimeError("New trusted initialization required")
        if type(ref) is not ObservationRef or type(scene_valid) is not bool:
            self.close()
            raise ValueError("Invalid association observation")
        previous = self._previous
        if ref.session_id != previous.session_id or (
            ref.frame_index <= previous.frame_index
            or ref.timestamp_ns < previous.timestamp_ns
        ):
            self.close()
            raise ValueError("New session required after identity/order violation")
        if (ref.frame_index != previous.frame_index + 1
                or not 0 < ref.timestamp_ns-previous.timestamp_ns <= self._max_gap_ns):
            return self._lose(ref, "missing_or_unordered_observation")
        if not scene_valid:
            return self._lose(ref, "unknown_scene")
        try:
            shape = _frame_shape(frame)
        except ValueError:
            self.close()
            raise
        if shape != self._shape:
            return self._lose(ref, "geometry_changed")
        h, w = shape
        x1, y1, x2, y2 = self._box
        r = self._radius
        if not (r <= x1 and r <= y1 and x2+r <= w and y2+r <= h):
            return self._lose(ref, "search_outside_frame")
        try:
            region = _gray_region(frame, (x1-r, y1-r, x2+r, y2+r))
            scores = self._raw_match(region, template)
        except cv2.error:
            self.close()
            raise
        if scores.shape != (2*r+1, 2*r+1) or not np.isfinite(scores).all():
            return self._lose(ref, "invalid_match_surface")
        self._normalize_scores(scores, template)
        error, _, (dx, dy), _ = cv2.minMaxLoc(scores)
        if not isfinite(error) or error > self._max_error:
            return self._lose(ref, "appearance_mismatch")
        if dx in (0, 2*r) or dy in (0, 2*r):
            return self._lose(ref, "search_edge")
        # Nearby displacements describe one local minimum. Compare against
        # all distinct positions in the bounded region, not only one peak.
        k = self._distinct_radius
        scores[max(0, dy-k):dy+k+1, max(0, dx-k):dx+k+1] = np.inf
        rival = float(scores.min())
        separation = rival-error
        if not isfinite(separation) or separation < self._min_separation:
            return self._lose(ref, "ambiguous_match")
        if not self._candidate_has_texture(region, dx, dy, template):
            return self._lose(ref, "insufficient_match_texture")
        box = (x1+dx-r, y1+dy-r, x2+dx-r, y2+dy-r)
        self._box, self._previous = box, ref
        return AssociationCandidate(ref, box, "visual_candidate", error, separation)


class OfflineCorrelationAssociation(OfflineTemplateAssociation):
    """Opt-in laboratory hypothesis with centered normalized correlation.

    Dissimilarity (1-r)/2, r in [-1, 1], is not the SSD error or a probability.
    Parameters require separate validation. The fixed template, ROI bounds,
    rival separation and terminal rejection remain in force. A positive affine
    intensity change can preserve correlation; it does not establish identity.
    """

    def _raw_match(self, region: np.ndarray, template: np.ndarray) -> np.ndarray:
        return cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)

    def _normalize_scores(self, scores: np.ndarray, template: np.ndarray) -> None:
        np.clip(scores, -1, 1, out=scores)
        np.subtract(1, scores, out=scores)
        scores *= 0.5

    def _candidate_has_texture(self, region: np.ndarray, dx: int, dy: int,
                               template: np.ndarray) -> bool:
        h, w = template.shape
        return float(region[dy:dy+h, dx:dx+w].std()) / 255 >= self._min_texture
