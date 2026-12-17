"""Single-pass grayscale tracker and nominal visual crossing laboratory."""

from collections.abc import Callable, Iterable
from dataclasses import replace

import numpy as np

from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile
from sanvic.offline_visual_crossing_trial import VisualSample, VisualTrialReport, visual_crossing_trial
from sanvic.offline_visual_roi import VisualRoiProjection
from sanvic.temporal import MAX_NS, ObservationRef


def run_visual_crossing_lab(
    session_id: str, frames: Iterable[tuple[ObservationRef, np.ndarray | None]], *,
    expected_ns: tuple[int, ...], source_closed: Callable[[], bool],
    seed_box: tuple[int, int, int, int], projection: VisualRoiProjection,
    boundary_mm: float, uncertainty_mm: float, max_span_ns: int,
    profile: TrackingProfile = TrackingProfile(),
) -> VisualTrialReport:
    """Consume frames once; publish no report until the source checks EOF.

    Caller verifies bytes, native PTS, fixed scene and authorization. The
    result is visual DEV only, never a physical event or runtime output.
    No frame or per-frame trace is retained by this adapter.
    """
    if (type(expected_ns) is not tuple or not 2 <= len(expected_ns) <= 4096
            or any(type(v) is not int or not 0 <= v <= MAX_NS for v in expected_ns)
            or expected_ns[0] != 0 or any(b <= a for a, b in zip(expected_ns, expected_ns[1:]))
            or not callable(source_closed) or type(projection) is not VisualRoiProjection):
        raise ValueError('Invalid visual source profile')
    tracker = BottleTracker(session_id, seed_box, profile=profile)
    source = iter(frames)
    shape = projection.grid_size[::-1]

    def observations():
        for index, (ref, gray) in enumerate(source):
            if (type(ref) is not ObservationRef or index >= len(expected_ns)
                    or ref.session_id != session_id or ref.frame_index != index
                    or ref.timestamp_ns != expected_ns[index]
                    or (gray is not None and (type(gray) is not np.ndarray or gray.shape != shape))):
                raise ValueError('Visual frame does not match source profile')
            track = tracker.update(ref, gray)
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
