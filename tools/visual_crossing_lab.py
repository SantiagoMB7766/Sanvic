"""Single-pass grayscale tracker and nominal visual crossing laboratory."""

from collections.abc import Callable, Iterable
from dataclasses import replace
from math import isfinite

import cv2
import numpy as np

from sanvic.detection import COCO_LABELS, Detection, ObjectDetector
from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile
from sanvic.offline_visual_crossing_trial import VisualSample, VisualTrialReport, visual_crossing_trial
from sanvic.offline_visual_roi import VisualRoiProjection
from sanvic.temporal import MAX_NS, ObservationRef


def _bottle_box(
    detections: tuple[Detection, ...], shape: tuple[int, int],
) -> tuple[float, float, float, float] | None:
    """Accept exactly one current Bottle detection in the source grid."""
    if type(detections) is not tuple or len(detections) > 1000:
        raise ValueError('Invalid detector result')
    selected = None
    count = 0
    height, width = shape
    for detection in detections:
        if (type(detection) is not Detection or type(detection.class_id) is not int
                or not 0 <= detection.class_id < len(COCO_LABELS)
                or detection.label != COCO_LABELS[detection.class_id]
                or type(detection.score) not in (int, float)
                or not isfinite(detection.score) or not 0 < detection.score <= 1):
            raise ValueError('Invalid detector result')
        box = detection.box_xyxy
        if (type(box) is not tuple or len(box) != 4
                or any(type(v) not in (int, float) or not isfinite(v) for v in box)):
            raise ValueError('Invalid detector box')
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ValueError('Invalid detector box')
        if detection.label == 'bottle':
            selected = box
            count += 1
    return selected if count == 1 else None


def run_visual_crossing_lab(
    session_id: str, frames: Iterable[tuple[ObservationRef, np.ndarray | None]], *,
    expected_ns: tuple[int, ...], source_closed: Callable[[], bool],
    seed_box: tuple[int, int, int, int], projection: VisualRoiProjection,
    boundary_mm: float, uncertainty_mm: float, max_span_ns: int,
    profile: TrackingProfile = TrackingProfile(),
    detector: ObjectDetector | None = None,
) -> VisualTrialReport:
    """Consume frames once; publish no report until the source checks EOF.

    Caller verifies bytes, native PTS, fixed scene and authorization. The
    result is visual DEV only, never a physical event or runtime output.
    No frame or per-frame trace is retained by this adapter.
    With an explicit detector, frames must be BGR uint8 on the same grid.
    Every admitted anchor needs a unique current Bottle box containing its
    vertices; a missing or contradictory box breaks the visual segment.
    Detector ownership stays with the caller; no model is loaded here.
    """
    if (type(expected_ns) is not tuple or not 2 <= len(expected_ns) <= 4096
            or any(type(v) is not int or not 0 <= v <= MAX_NS for v in expected_ns)
            or expected_ns[0] != 0 or any(b <= a for a, b in zip(expected_ns, expected_ns[1:]))
            or not callable(source_closed) or type(projection) is not VisualRoiProjection):
        raise ValueError('Invalid visual source profile')
    tracker = BottleTracker(session_id, seed_box, profile=profile)
    source = iter(frames)
    shape = projection.grid_size[::-1]
    frame_shape = shape if detector is None else (*shape, 3)

    def observations():
        unseeded = False
        for index, (ref, frame) in enumerate(source):
            if (type(ref) is not ObservationRef or index >= len(expected_ns)
                    or ref.session_id != session_id or ref.frame_index != index
                    or ref.timestamp_ns != expected_ns[index]
                    or (frame is not None and (type(frame) is not np.ndarray or frame.shape != frame_shape))):
                raise ValueError('Visual frame does not match source profile')
            if detector is None:
                track = tracker.update(ref, frame)
            else:
                if frame is not None and frame.dtype != np.uint8:
                    raise ValueError('Invalid BGR visual frame')
                if unseeded:
                    # No seed is silently created at a later timestamp.
                    yield VisualSample(index, ref.timestamp_ns, None, None)
                    continue
                box = None if frame is None else _bottle_box(detector.detect(frame), shape)
                gray = None if box is None else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                track = tracker.update(ref, gray, support_box=box)
                if index == 0 and track.center is None:
                    unseeded = True
            interval = (projection.interval(track.center, track.corners)
                        if track.center is not None and track.corners is not None else None)
            yield VisualSample(index, ref.timestamp_ns, track.segment if interval is not None else None, interval)

    try:
        report = visual_crossing_trial(
            observations(), boundary_mm=boundary_mm, uncertainty_mm=uncertainty_mm,
            max_gap_ns=profile.max_gap_ns, max_span_ns=max_span_ns,
            expected_samples=len(expected_ns), source_closed=True,
        )
        # Exhaustion alone does not establish a successful decoder close.
        closed = source_closed()
        if type(closed) is not bool:
            raise ValueError('Invalid source closure status')
        if not closed:
            return replace(report, outcome='abstain', reason='incomplete_clip', bracket=None)
        return report
    finally:
        tracker.close()
        close = getattr(source, 'close', None)
        if close is not None:
            close()
