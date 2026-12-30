"""Single-pass grayscale tracker and nominal visual crossing laboratory."""

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from math import ceil, isfinite
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.detection import COCO_LABELS, Detection, ObjectDetector
from sanvic.offline_bottle_tracking import BottleTracker, PartialSupport, TrackingProfile, VisualTrack
from sanvic.offline_visual_crossing_trial import VisualSample, VisualTrialReport, visual_crossing_trial
from sanvic.offline_visual_roi import VisualRoiProjection
from sanvic.resources import peak_rss_bytes
from sanvic.temporal import MAX_NS, ObservationRef


def _bottle_support(
    detections: tuple[Detection, ...], shape: tuple[int, int],
) -> tuple[int, tuple[float, float, float, float] | None]:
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
    return count, selected if count == 1 else None


def _bottle_box(
    detections: tuple[Detection, ...], shape: tuple[int, int],
) -> tuple[float, float, float, float] | None:
    return _bottle_support(detections, shape)[1]


def _validate_profile(expected_ns, source_closed, projection):
    if (type(expected_ns) is not tuple or not 2 <= len(expected_ns) <= 4096
            or any(type(v) is not int or not 0 <= v <= MAX_NS for v in expected_ns)
            or expected_ns[0] != 0 or any(b <= a for a, b in zip(expected_ns, expected_ns[1:]))
            or not callable(source_closed) or type(projection) is not VisualRoiProjection):
        raise ValueError('Invalid visual source profile')


def _checked_frames(source, session_id, expected_ns, frame_shape, *, bgr):
    for index, (ref, frame) in enumerate(source):
        if (type(ref) is not ObservationRef or index >= len(expected_ns)
                or ref.session_id != session_id or ref.frame_index != index
                or ref.timestamp_ns != expected_ns[index]
                or (frame is not None and (type(frame) is not np.ndarray or frame.shape != frame_shape))):
            raise ValueError('Visual frame does not match source profile')
        if bgr and frame is not None and frame.dtype != np.uint8:
            raise ValueError('Invalid BGR visual frame')
        yield index, ref, frame


def _hybrid_step(tracker, ref, frame, detector, shape, *, gray=None):
    """Apply the same detector veto in visual and physical lab pipelines."""
    count, box = (0, None) if frame is None else _bottle_support(detector.detect(frame), shape)
    observed_gray = (None if box is None else gray if gray is not None
                     else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    track = tracker.update(ref, observed_gray, support_box=box)
    if frame is None:
        return track, 'missing_frame'
    if box is None:
        return track, 'multiple_bottles' if count else 'no_bottle'
    return track, track.reason


class _VisualArm:
    """Independent per-mode state, shared by standalone and paired paths."""

    def __init__(self, tracker, projection, detector):
        self.tracker = tracker
        self.projection = projection
        self.detector = detector
        self.unseeded = False
        self.latest = None

    def observe(self, index, ref, frame, *, gray=None):
        if self.detector is None:
            track = self.tracker.update(ref, frame if gray is None else gray)
        else:
            if self.unseeded:
                self.latest = VisualTrack(ref, None, None, None, 'unseeded')
                return VisualSample(index, ref.timestamp_ns, None, None)
            track, cause = _hybrid_step(self.tracker, ref, frame, self.detector,
                                    self.projection.grid_size[::-1], gray=gray)
            self.latest = track if cause == track.reason else replace(track, reason=cause)
            if index == 0 and track.center is None:
                self.unseeded = True
        interval = (self.projection.interval(track.center, track.corners)
                    if track.center is not None and track.corners is not None else None)
        return VisualSample(index, ref.timestamp_ns, track.segment if interval is not None else None, interval)


def _closed_report(report, closed):
    if type(closed) is not bool:
        raise ValueError('Invalid source closure status')
    if not closed:
        return replace(report, outcome='abstain', reason='incomplete_clip', bracket=None)
    return report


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
    _validate_profile(expected_ns, source_closed, projection)
    tracker = BottleTracker(session_id, seed_box, profile=profile)
    arm = _VisualArm(tracker, projection, detector)
    source = iter(frames)
    shape = projection.grid_size[::-1]
    frame_shape = shape if detector is None else (*shape, 3)

    def observations():
        for index, ref, frame in _checked_frames(
            source, session_id, expected_ns, frame_shape, bgr=detector is not None,
        ):
            yield arm.observe(index, ref, frame)

    try:
        report = visual_crossing_trial(
            observations(), boundary_mm=boundary_mm, uncertainty_mm=uncertainty_mm,
            max_gap_ns=profile.max_gap_ns, max_span_ns=max_span_ns,
            expected_samples=len(expected_ns), source_closed=True,
        )
        return _closed_report(report, source_closed())
    finally:
        tracker.close()
        close = getattr(source, 'close', None)
        if close is not None:
            close()


class _Timing:
    def __init__(self):
        self.wall = []
        self.cpu = []

    def measure(self, action):
        wall, cpu = perf_counter_ns(), process_time_ns()
        try:
            return action()
        finally:
            self.wall.append(perf_counter_ns()-wall)
            self.cpu.append(process_time_ns()-cpu)

    def report(self):
        ordered = sorted(self.wall)
        return dict(calls=len(ordered), wall_ns=sum(ordered), cpu_ns=sum(self.cpu),
                    p95_wall_ns=ordered[ceil(.95*len(ordered))-1] if len(ordered) >= 20 else None)


class _MeasuredDetector:
    def __init__(self, detector):
        self.detector = detector
        self.timing = _Timing()
        self.latest = None

    def detect(self, frame):
        self.latest = self.timing.measure(lambda: self.detector.detect(frame))
        return self.latest


def _partial_gate(sink, permitted) -> None:
    if sink is None and permitted is None:
        return
    if not callable(sink) or not callable(permitted):
        raise ValueError('Partial diagnostics require a private sink and live permission')
    if permitted() is not True:
        raise PermissionError('Partial diagnostics withdrawn')


def compare_visual_crossing_lab(
    session_id: str, frames: Iterable[tuple[ObservationRef, np.ndarray | None]], *,
    expected_ns: tuple[int, ...], source_closed: Callable[[], bool],
    seed_box: tuple[int, int, int, int], projection: VisualRoiProjection,
    boundary_mm: float, uncertainty_mm: float, max_span_ns: int,
    detector: ObjectDetector, profile: TrackingProfile = TrackingProfile(),
    observe: Callable[[ObservationRef, np.ndarray | None, tuple[Detection, ...] | None,
                       VisualSample, VisualSample], None] | None = None,
    recovery_pool: ThreadPoolExecutor | None = None,
    track_sink: Callable[[VisualTrack], None] | None = None,
    partial_sink: Callable[[PartialSupport], None] | None = None,
    partial_permitted: Callable[[], bool] | None = None,
) -> dict:
    """Compare two independent visual states on one authorized BGR stream.

    Only bounded temporal metadata (up to 4096 rows per arm) is retained.
    The same grayscale conversion is shared, but neither arm supplies its
    track to the other. Timings are descriptive, not isolated benchmarks.
    References must be compared separately after this function returns.
    The optional trusted observer receives provisional rows, never a closure
    or a publication permit. It must not retain or modify the frame.
    A private partial sink is opt-in and provisional, carries only sparse
    geometry, and must not publish before verified closure and commit.
    """
    _validate_profile(expected_ns, source_closed, projection)
    if not callable(getattr(detector, 'detect', None)):
        raise ValueError('Expected an explicit local detector')
    _partial_gate(partial_sink, partial_permitted)
    extra = (dict(seed_guard=True, partial_support=True, diagnostic_only=True)
             if partial_sink is not None else {})
    trackers = (
        BottleTracker(session_id, seed_box, profile=profile, recovery_pool=recovery_pool),
        BottleTracker(session_id, seed_box, profile=profile, recovery_pool=recovery_pool, **extra),
    )
    measured = _MeasuredDetector(detector)
    arms = (_VisualArm(trackers[0], projection, None),
            _VisualArm(trackers[1], projection, measured))
    source = iter(frames)
    rows = ([], [])
    steps = (_Timing(), _Timing())
    conversion = _Timing()
    shape = (*projection.grid_size[::-1], 3)
    trial = dict(boundary_mm=boundary_mm, uncertainty_mm=uncertainty_mm,
                 max_gap_ns=profile.max_gap_ns, max_span_ns=max_span_ns,
                 expected_samples=len(expected_ns))
    wall, cpu = perf_counter_ns(), process_time_ns()
    try:
        # Validate the decision profile before decoding or calling the model.
        visual_crossing_trial((), **trial, source_closed=False)
        for index, ref, frame in _checked_frames(
            source, session_id, expected_ns, shape, bgr=True,
        ):
            gray = None if frame is None else conversion.measure(
                lambda: cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
            measured.latest = None  # None means no call; () is a real empty result.
            rows[0].append(steps[0].measure(lambda: arms[0].observe(index, ref, gray)))
            _partial_gate(partial_sink, partial_permitted)
            rows[1].append(steps[1].measure(lambda: arms[1].observe(index, ref, frame, gray=gray)))
            if observe is not None:
                observe(ref, frame, measured.latest, rows[0][-1], rows[1][-1])
            if track_sink is not None:
                # After the guarded observer has acknowledged this frame.
                track_sink(arms[1].latest)
            _partial_gate(partial_sink, partial_permitted)
            if partial_sink is not None and trackers[1].partial is not None:
                partial_sink(trackers[1].partial)
                _partial_gate(partial_sink, partial_permitted)
        closed = source_closed()
        if type(closed) is not bool:
            raise ValueError('Invalid source closure status')
        reports = tuple(visual_crossing_trial(arm_rows, **trial, source_closed=closed)
                        for arm_rows in rows)
    finally:
        for tracker in trackers:
            tracker.close()
        close = getattr(source, 'close', None)
        if close is not None:
            close()
    _partial_gate(partial_sink, partial_permitted)
    counts = dict(both_observed=0, baseline_only=0, hybrid_only=0, neither_observed=0)
    for baseline, hybrid in zip(*rows):
        a, b = baseline.coordinate_mm is not None, hybrid.coordinate_mm is not None
        key = 'both_observed' if a and b else 'baseline_only' if a else 'hybrid_only' if b else 'neither_observed'
        counts[key] += 1
    return dict(
        kind='paired_visual_diagnostic', physical_event_emitted=False,
        expected_samples=len(expected_ns), source_closed=closed,
        baseline=asdict(reports[0]), hybrid=asdict(reports[1]),
        observation_pairs=counts, outcome_agrees=reports[0].outcome == reports[1].outcome,
        timing=dict(wall_ns=perf_counter_ns()-wall, cpu_ns=process_time_ns()-cpu,
                    conversion=conversion.report(), baseline_steps=steps[0].report(),
                    hybrid_steps=steps[1].report(), detector=measured.timing.report(),
                    process_peak_rss_bytes=peak_rss_bytes()),
    )
