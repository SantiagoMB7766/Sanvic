"""Offline image-plane relations between two uniquely visible object categories."""
from dataclasses import dataclass
from math import hypot

import numpy as np

from .detection import Detection, ObjectDetector
from .images import bgr_frame_size
from .temporal import MAX_NS, ObservationRef

# Local experimental labels, not shared semantics or calibrated probabilities.
RELATION_LABELS = ('approaching', 'stable_distance', 'separating')
Bounds = tuple[float, float]
Point = tuple[float, float]


def _number(v: object, low: float, high: float) -> bool:
    return type(v) in (float, int) and low <= v <= high


@dataclass(frozen=True, slots=True)
class MotionSettings:
    first_class: int
    second_class: int
    min_score: float
    max_gap_ns: int
    change_per_second: float

    def __post_init__(self) -> None:
        # Approved COCO object categories 24..79; no people or animals/vehicles.
        if (any(type(c) is not int or not 24 <= c < 80
                for c in (self.first_class, self.second_class))
                or self.first_class == self.second_class
                or not _number(self.min_score, 0, 1) or self.min_score == 0
                or type(self.max_gap_ns) is not int or not 0 < self.max_gap_ns <= MAX_NS
                or not _number(self.change_per_second, 0, 100)
                or self.change_per_second == 0):
            raise ValueError('Invalid motion settings')


@dataclass(frozen=True, slots=True)
class MotionEvidence:
    ref: ObservationRef
    reason: str
    distance: Bounds | None = None
    delta: Bounds | None = None
    displacement: tuple[Bounds, Bounds] | None = None
    label: int | None = None

    @property
    def scores(self) -> tuple[float, ...] | None:
        """Categorical support for the experimental temporal segmenter, not confidence."""
        return None if self.label is None else tuple(float(i == self.label) for i in range(3))


@dataclass(frozen=True, slots=True)
class _Pair:
    first: Point
    second: Point
    radius: float
    distance: Bounds
    shape: tuple[int, int]


def _bounds(distance: float, error: float) -> Bounds:
    return max(0., distance-error), min(1., distance+error)


def _distance(a: Point, b: Point) -> float:
    return hypot(a[0]-b[0], a[1]-b[1])


class RelativeMotion:
    """Adjacent image observations only; no identity association or extrapolation.

    center_error_px is an externally supplied per-center engineering tolerance,
    not derived from detector confidence or a certified physical error bound.
    Scene stability and visibility must be supplied by the caller.
    """

    def __init__(self, settings: MotionSettings) -> None:
        if type(settings) is not MotionSettings:
            raise ValueError('Expected motion settings')
        self._settings = settings
        self._previous: ObservationRef | None = None
        self._pair: _Pair | None = None

    def _select(self, detections: tuple[Detection, ...], width: int, height: int,
                radius: float) -> tuple[_Pair | None, str]:
        if type(detections) is not tuple or len(detections) > 1000:
            raise ValueError('Expected bounded detection tuple')
        selected: dict[int, Point] = {}
        target = (self._settings.first_class, self._settings.second_class)
        diagonal = hypot(width, height)
        seen: set[int] = set()
        for detection in detections:
            if type(detection) is not Detection or type(detection.class_id) is not int:
                raise ValueError('Invalid detection')
            if detection.class_id not in target:
                continue
            if detection.class_id in seen:
                return None, 'ambiguous_category'
            seen.add(detection.class_id)
            b = detection.box_xyxy
            if (not _number(detection.score, 0, 1) or type(b) is not tuple or len(b) != 4
                    or not all(_number(v, 0, limit) for v, limit in zip(b, (width,height,width,height)))
                    or not (b[0] < b[2] and b[1] < b[3])):
                return None, 'invalid_box'
            if detection.score >= self._settings.min_score:
                selected[detection.class_id] = ((b[0]+b[2])/(2*diagonal), (b[1]+b[3])/(2*diagonal))
        if len(selected) != 2:
            return None, 'missing_or_low_score'
        a, b = selected[target[0]], selected[target[1]]
        e = radius/diagonal
        return _Pair(a, b, e, _bounds(_distance(a,b), 2*e), (width,height)), 'visible'

    def _validate_observation(self, ref: ObservationRef, width: int, height: int,
                              scene_valid: bool, center_error_px: float | None) -> None:
        if (type(ref) is not ObservationRef or type(scene_valid) is not bool
                or any(type(v) is not int or not 1 <= v <= 16384 for v in (width,height))
                or (center_error_px is not None and not _number(center_error_px, 0, hypot(width,height)))):
            raise ValueError('Invalid observation or tolerance')
        prev = self._previous
        if prev is not None and (ref.session_id != prev.session_id
                or ref.frame_index <= prev.frame_index or ref.timestamp_ns < prev.timestamp_ns):
            raise ValueError('Mixed session or nonmonotonic observation')

    def update(self, ref: ObservationRef, detections: tuple[Detection, ...] | None, *,
               width: int, height: int, scene_valid: bool,
               center_error_px: float | None) -> MotionEvidence:
        self._validate_observation(ref, width, height, scene_valid, center_error_px)
        prev = self._previous
        if not scene_valid or center_error_px is None or detections is None:
            reason = 'scene_invalid' if not scene_valid else (
                'no_error_tolerance' if center_error_px is None else 'unobserved')
            self._previous, self._pair = ref, None
            return MotionEvidence(ref, reason)
        pair, reason = self._select(detections, width, height, center_error_px)
        old = self._pair
        self._previous, self._pair = ref, pair
        if pair is None:
            return MotionEvidence(ref, reason)
        if prev is None or old is None:
            return MotionEvidence(ref, 'initialization', pair.distance)
        dt = ref.timestamp_ns-prev.timestamp_ns
        if dt == 0:
            self._pair = None
            return MotionEvidence(ref, 'timestamp_tie')
        if ref.frame_index != prev.frame_index+1 or dt > self._settings.max_gap_ns:
            return MotionEvidence(ref, 'observation_gap', pair.distance)
        if old.shape != pair.shape:
            return MotionEvidence(ref, 'shape_change', pair.distance)
        delta = (pair.distance[0]-old.distance[1], pair.distance[1]-old.distance[0])
        tolerance = self._settings.change_per_second*(dt/1_000_000_000)
        label = (0 if delta[1] < -tolerance else 2 if delta[0] > tolerance else
                 1 if delta[0] >= -tolerance and delta[1] <= tolerance else None)
        e = old.radius+pair.radius
        displacement = (_bounds(_distance(old.first,pair.first), e),
                        _bounds(_distance(old.second,pair.second), e))
        return MotionEvidence(ref, 'supported' if label is not None else 'uncertain_change',
                              pair.distance, delta, displacement, label)

    def observe_frame(self, ref: ObservationRef, frame: np.ndarray, detector: ObjectDetector, *,
                      scene_valid: bool, center_error_px: float | None) -> MotionEvidence:
        """Use an explicitly supplied local detector once; retain no pixels or model."""
        height, width = bgr_frame_size(frame)
        detections = None
        if scene_valid is True and center_error_px is not None:
            # Reject inadmissible observations before spending detector resources.
            self._validate_observation(ref, width, height, scene_valid, center_error_px)
            detections = detector.detect(frame)
        return self.update(ref, detections, width=width, height=height,
                           scene_valid=scene_valid, center_error_px=center_error_px)
