"""Separate opt-in multi-object crossing laboratory with a global visual veto."""

from dataclasses import dataclass, replace

import numpy as np

from .detection import Detection
from .offline_background_guard import BackgroundCheck, BackgroundGuard, Point, RADIUS, SIDE
from .offline_multi_bottle import _bottles
from .offline_multi_crossing import GeometrySupport
from .offline_multi_visual import OfflineMultiVisual, VisualCrossingFrame
from .temporal import Interval, ObservationRef


@dataclass(frozen=True, slots=True)
class GuardedFrame:
    background: BackgroundCheck
    visual: VisualCrossingFrame


class _GuardBase:
    """Reject the entire scene on unreliable registration, without re-seeding."""

    def __init__(
        self, initial: ObservationRef, seeds: tuple[Detection, ...],
        anchors: tuple[tuple[int, int, int, int], ...], gray: np.ndarray, *,
        origins: tuple[Point, ...], background_limit_px: float,
        max_shift_px: float, duplicate_iou: float, max_gap_ns: int,
        margin: float, max_crossing_ns: int,
    ) -> None:
        self._guard = BackgroundGuard(gray, origins, max_shift_px=background_limit_px)
        self._origins = origins
        self._grid = gray.shape[::-1]
        self._profile = dict(max_shift_px=max_shift_px, duplicate_iou=duplicate_iou,
                             max_gap_ns=max_gap_ns, margin=margin, max_crossing_ns=max_crossing_ns)
        self._origin = self._last = initial
        self._stable = False
        self._closed = False
        self._cut = False
        try:
            if self._overlap(seeds):
                raise ValueError("Initial bottle overlaps background search area")
            self._visual = OfflineMultiVisual(
                initial, seeds, anchors, gray, **self._profile,
            )
        except BaseException:
            self._guard.close()
            raise

    def _overlap(self, detections: tuple[Detection, ...]) -> bool:
        return any(left < x+SIDE+RADIUS and top < y+SIDE+RADIUS
                   and right > x-RADIUS and bottom > y-RADIUS
                   for _, (left, top, right, bottom) in _bottles(detections, self._grid)
                   for x, y in self._origins)

    def close(self) -> None:
        self._closed = True
        self._guard.close()
        self._visual.close()

    def _background(self, gray, detections, scene_valid):
        if type(scene_valid) is not bool:
            raise ValueError("Invalid scene flag")
        if not scene_valid:
            return BackgroundCheck("invalid_scene")
        if gray is None:
            return BackgroundCheck("missing_frame")
        if self._overlap(detections):
            return BackgroundCheck("foreground_overlap")
        return self._guard.check(gray)


class GuardedCrossing(_GuardBase):
    """Terminal veto for the entire session."""

    def update(self, ref: ObservationRef, gray: np.ndarray | None,
               detections: tuple[Detection, ...], *, scene_valid: bool,
               supports: tuple[GeometrySupport | None, ...]) -> GuardedFrame:
        if self._closed:
            raise RuntimeError("Guarded crossing closed")
        try:
            if type(scene_valid) is not bool:
                raise ValueError("Invalid scene flag")
            if self._cut:
                check = BackgroundCheck("previous_cut")
            else:
                check = self._background(gray, detections, scene_valid)
            # Even on veto, validate every binding and retain the scheduled row.
            frame = self._visual.update(ref, gray, detections, scene_valid=check.admitted,
                                        supports=supports)
            if not check.admitted:
                self._cut = True
                self._guard.close()
            return GuardedFrame(check, frame)
        except BaseException:
            self.close()
            raise


@dataclass(frozen=True, slots=True)
class SegmentFrame:
    ref: ObservationRef
    origin: ObservationRef | None
    background: BackgroundCheck
    status: str
    visual: VisualCrossingFrame | None


def _native(frame: VisualCrossingFrame, origin: ObservationRef) -> VisualCrossingFrame:
    """Undo the zero-based tracker clock, including nested evidence."""
    def absolute(ref):
        return ObservationRef(origin.session_id, origin.timestamp_ns + ref.timestamp_ns,
                              origin.frame_index + ref.frame_index)

    def remap(item):
        return None if item is None else replace(item, ref=absolute(item.ref))

    temporal = frame.temporal
    crossings = []
    for crossing in temporal.crossings:
        decision = crossing.decision
        span = decision.interval
        if span is not None:
            decision = replace(
                decision, interval=Interval(origin.timestamp_ns + span.start_ns,
                                            origin.timestamp_ns + span.end_ns),
                evidence_frame_indexes=tuple(origin.frame_index + i
                                             for i in decision.evidence_frame_indexes))
        crossings.append(replace(crossing, decision=decision))
    return VisualCrossingFrame(
        replace(temporal, association=remap(temporal.association), crossings=tuple(crossings)),
        tuple(replace(e, track=remap(e.track), partial=remap(e.partial),
                      last_full=None if e.last_full is None else absolute(e.last_full))
              for e in frame.evidence))


class SegmentedCrossing(_GuardBase):
    """Start independent tracks after two good frames against the ORIGINAL background."""

    def update(
        self, ref: ObservationRef, gray: np.ndarray | None, detections: tuple[Detection, ...],
        *, scene_valid: bool, origin: ObservationRef | None,
        supports: tuple[GeometrySupport | None, ...],
        restart_anchors: tuple[tuple[int, int, int, int], ...] | None = None,
    ) -> SegmentFrame:
        if self._closed:
            raise RuntimeError("Segmented crossing closed")
        try:
            last = self._last
            if (type(ref) is not ObservationRef or ref.session_id != last.session_id
                    or ref.frame_index <= last.frame_index or ref.timestamp_ns < last.timestamp_ns):
                raise ValueError("Invalid native clock")
            bottles = _bottles(detections, self._grid)
            if gray is not None and (type(gray) is not np.ndarray or gray.shape[::-1] != self._grid
                                     or gray.dtype != np.uint8):
                raise ValueError("Invalid native frame")
            check = self._background(gray, detections, scene_valid)
            if (ref.frame_index != last.frame_index + 1
                    or not 0 < ref.timestamp_ns - last.timestamp_ns <= self._profile["max_gap_ns"]):
                check = BackgroundCheck("clock_gap")
            self._last = ref
            if self._cut:
                if origin is not None or type(supports) is not tuple or supports:
                    raise ValueError("No geometry between segments")
                ready = self._stable and check.admitted
                self._stable = check.admitted
                if restart_anchors is None:
                    return SegmentFrame(ref, None, check, "ready" if ready else "waiting", None)
                if not ready:
                    raise ValueError("Restart requires two consecutive stable frames")
                # All bottle proposals participate, including duplicate competitors.
                seeds = tuple(detections[i] for i, _ in bottles)
                self._visual = OfflineMultiVisual(ObservationRef(ref.session_id, 0, 0),
                                                  seeds, restart_anchors, gray, **self._profile)
                self._origin = ref
                self._cut = False
                return SegmentFrame(ref, ref, check, "started", None)

            if (restart_anchors is not None or type(origin) is not ObservationRef
                    or origin != self._origin or type(supports) is not tuple
                    or len(supports) > 8):
                raise ValueError("Wrong active segment")
            local = ObservationRef(ref.session_id, ref.timestamp_ns - origin.timestamp_ns,
                                   ref.frame_index - origin.frame_index)
            for item in supports:
                if item is not None and (type(item) is not GeometrySupport
                                         or type(item.ref) is not ObservationRef or item.ref != ref):
                    raise ValueError("Wrong native geometry reference")
            visual = self._visual.update(
                local, gray, detections, scene_valid=check.admitted,
                supports=tuple(None if item is None else replace(item, ref=local)
                               for item in supports))
            if not check.admitted:
                self._cut = True
                self._stable = False
                self._visual.close()
            return SegmentFrame(ref, origin, check, "cut" if self._cut else "tracking",
                                _native(visual, origin))
        except BaseException:
            self.close()
            raise
