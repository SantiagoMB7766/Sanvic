"""Separate opt-in multi-object crossing laboratory with a global visual veto."""

from dataclasses import dataclass

import numpy as np

from .detection import Detection
from .offline_background_guard import BackgroundCheck, BackgroundGuard, Point, RADIUS, SIDE
from .offline_multi_bottle import _bottles
from .offline_multi_crossing import GeometrySupport
from .offline_multi_visual import OfflineMultiVisual, VisualCrossingFrame
from .temporal import ObservationRef


@dataclass(frozen=True, slots=True)
class GuardedFrame:
    background: BackgroundCheck
    visual: VisualCrossingFrame


class GuardedCrossing:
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
        self._closed = False
        self._cut = False
        try:
            if self._overlap(seeds):
                raise ValueError("Initial bottle overlaps background search area")
            self._visual = OfflineMultiVisual(
                initial, seeds, anchors, gray, max_shift_px=max_shift_px,
                duplicate_iou=duplicate_iou, max_gap_ns=max_gap_ns,
                margin=margin, max_crossing_ns=max_crossing_ns,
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
            elif not scene_valid:
                check = BackgroundCheck("invalid_scene")
            elif gray is None:
                check = BackgroundCheck("missing_frame")
            elif self._overlap(detections):
                check = BackgroundCheck("foreground_overlap")
            else:
                check = self._guard.check(gray)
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
