"""Experimental visual veto for externally supported offline crossings."""

from dataclasses import dataclass

import numpy as np

from .detection import Detection
from .offline_bottle_tracking import BottleTracker, PartialSupport, VisualTrack, _gray, _inside
from .offline_multi_crossing import GeometrySupport, MultiCrossingFrame, OfflineMultiCrossing
from .temporal import ObservationRef


@dataclass(frozen=True, slots=True)
class VisualEvidence:
    track: VisualTrack | None
    partial: PartialSupport | None
    last_full: ObservationRef | None
    status: str


@dataclass(frozen=True, slots=True)
class VisualCrossingFrame:
    temporal: MultiCrossingFrame
    evidence: tuple[VisualEvidence, ...]


class OfflineMultiVisual:
    """One already decoded gray frame, up to eight independent visual anchors.

    The caller supplies authorized frames and independent geometry. An anchor
    may veto support, never generate it or revive a lost association.
    """

    def __init__(
        self, initial: ObservationRef, seeds: tuple[Detection, ...],
        anchors: tuple[tuple[int, int, int, int], ...], gray: np.ndarray, *,
        max_shift_px: float, duplicate_iou: float, max_gap_ns: int,
        margin: float, max_crossing_ns: int,
    ) -> None:
        _gray(gray)
        if (type(initial) is not ObservationRef or initial.frame_index != 0
                or initial.timestamp_ns != 0 or type(seeds) is not tuple
                or type(anchors) is not tuple or not 1 <= len(anchors) <= 8
                or len(seeds) != len(anchors)):
            raise ValueError("Invalid visual initialization")
        self._shape = gray.shape
        self._last = initial
        self._gap = max_gap_ns
        self._closed = False
        self._temporal = OfflineMultiCrossing(
            initial, seeds, grid_size=gray.shape[::-1], max_shift_px=max_shift_px,
            duplicate_iou=duplicate_iou, max_gap_ns=max_gap_ns, margin=margin,
            max_crossing_ns=max_crossing_ns,
        )
        self._tracks: list[BottleTracker | None] = []
        self._full: list[ObservationRef | None] = []
        try:
            for seed, box in zip(seeds, anchors, strict=True):
                tracker = BottleTracker(initial.session_id, box, seed_guard=True,
                                        partial_support=True)
                self._tracks.append(tracker)
                x, y, right, bottom = box
                if not _inside(np.array(((x, y), (right-1, bottom-1))), seed.box_xyxy):
                    raise ValueError("Anchor outside initial bottle")
                for other in anchors[:len(self._tracks)-1]:
                    if max(x, other[0]) < min(right, other[2]) and max(y, other[1]) < min(bottom, other[3]):
                        raise ValueError("Overlapping anchors")
                first = tracker.update(initial, gray, support_box=seed.box_xyxy)
                self._full.append(initial if first.reason == "seed" else None)
                if first.reason != "seed":
                    tracker.close()
                    self._tracks[-1] = None
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._closed = True
        self._temporal.close()
        for tracker in self._tracks:
            if tracker is not None:
                tracker.close()
        self._tracks.clear()
        self._full.clear()

    def update(
        self, ref: ObservationRef, gray: np.ndarray | None, detections: tuple[Detection, ...],
        *, scene_valid: bool, supports: tuple[GeometrySupport | None, ...],
    ) -> VisualCrossingFrame:
        if self._closed:
            raise RuntimeError("Visual composition closed")
        try:
            # Check even those bindings that the visual gate will withhold.
            self._temporal._validate(ref, detections, supports)
            if type(scene_valid) is not bool:
                raise ValueError("Invalid scene flag")
            if gray is not None:
                _gray(gray)
                if gray.shape != self._shape:
                    raise ValueError("Visual grid changed")
            uninterrupted = (scene_valid and ref.frame_index == self._last.frame_index + 1
                             and 0 < ref.timestamp_ns - self._last.timestamp_ns <= self._gap)
            observations = []
            admitted = []
            for tracker, support in zip(self._tracks, supports, strict=True):
                track = partial = None
                if uninterrupted and tracker is not None:
                    track = tracker.update(ref, gray)
                    partial = tracker.partial
                observations.append((track, partial))
                # Test containment only after tracking. Geometry cannot steer
                # the anchor, restore a segment or resolve competing boxes.
                ok = (track is not None and track.reason == "flow" and partial is None
                      and track.corners is not None and support is not None
                      and _inside(np.asarray(track.corners), support.proposal_box))
                admitted.append(support if ok else None)
            result = self._temporal.update(ref, detections, scene_valid=scene_valid,
                                           supports=tuple(admitted))
            self._last = ref
            evidence = []
            for i, (link, (track, partial)) in enumerate(zip(
                    result.association.links, observations, strict=True)):
                if link.box is None:
                    if self._tracks[i] is not None:
                        self._tracks[i].close()
                        self._tracks[i] = None
                    status = link.reason
                    track = partial = None
                elif track is None:
                    status = "seed_unavailable"
                elif partial is not None:
                    status = "partial_only"
                elif track.corners is None or track.reason != "flow":
                    status = track.reason
                elif not _inside(np.asarray(track.corners), link.box):
                    status = "outside_proposal"
                else:
                    status = "full_flow"
                    self._full[i] = ref
                evidence.append(VisualEvidence(track, partial, self._full[i], status))
            return VisualCrossingFrame(result, tuple(evidence))
        except BaseException:
            self.close()
            raise
