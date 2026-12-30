"""Offline composition of exclusive object association and temporal crossing.

External geometry/continuity must be independently admitted for the exact
seed, observation and proposal. No geometry is certified by a detector box.
Returned events are conditional visual crossing candidates, not physical facts.
"""

from dataclasses import dataclass

from .detection import Detection
from .offline_crossing import CrossingDecision, OfflineCrossing
from .offline_multi_bottle import MAX_DETECTIONS, BottleFrame, Box, OfflineMultiBottle
from .temporal import ObservationRef


@dataclass(frozen=True, slots=True)
class GeometrySupport:
    """Trusted caller's external geometry, never inferred from association alone."""

    ref: ObservationRef
    seed: int
    detection_index: int
    proposal_box: Box
    bounds: tuple[float, float]
    continuous: bool


@dataclass(frozen=True, slots=True)
class SeedCrossing:
    seed: int
    support_status: str
    decision: CrossingDecision


@dataclass(frozen=True, slots=True)
class MultiCrossingFrame:
    association: BottleFrame
    crossings: tuple[SeedCrossing, ...]


class OfflineMultiCrossing:
    """One detection batch, one crossing machine per explicit initial seed.

    No implicit initialization from a later detection, no re-identification.
    Missing/contradictory geometry clears only the affected temporal state.
    An invalid input closes the entire composition; EOF never emits an event.
    The caller must attest the geometry, visibility, camera and continuity
    independently. This class checks binding, not the truth of that attestation.
    """

    def __init__(
        self, initial: ObservationRef, seeds: tuple[Detection, ...], *,
        grid_size: tuple[int, int], max_shift_px: float, duplicate_iou: float,
        max_gap_ns: int, margin: float, max_crossing_ns: int,
    ) -> None:
        self._tracker = OfflineMultiBottle(initial, seeds, grid_size=grid_size,
                                           max_shift_px=max_shift_px,
                                           duplicate_iou=duplicate_iou,
                                           max_gap_ns=max_gap_ns)
        self._crossings = tuple(
            OfflineCrossing(initial.session_id, margin=margin, max_gap_ns=max_gap_ns,
                            max_crossing_ns=max_crossing_ns)
            for _ in seeds
        )
        self._closed = False

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._tracker.close()
            for crossing in self._crossings:
                crossing.close()

    def _validate(
        self, ref: ObservationRef, detections: tuple[Detection, ...],
        supports: tuple[GeometrySupport | None, ...],
    ) -> None:
        if (type(ref) is not ObservationRef or type(detections) is not tuple
                or len(detections) > MAX_DETECTIONS or type(supports) is not tuple
                or len(supports) != len(self._crossings)):
            raise ValueError("Invalid crossing frame")
        claimed = set()
        for seed, support in enumerate(supports):
            if support is None:
                continue
            if (type(support) is not GeometrySupport or type(support.ref) is not ObservationRef
                    or support.ref != ref or type(support.seed) is not int or support.seed != seed
                    or type(support.detection_index) is not int
                    or not 0 <= support.detection_index < len(detections)
                    or support.detection_index in claimed
                    or type(support.continuous) is not bool
                    or type(support.bounds) is not tuple or len(support.bounds) != 2
                    or any(type(v) not in (int, float) for v in support.bounds)
                    or not -1 <= support.bounds[0] <= support.bounds[1] <= 1
                    or type(support.proposal_box) is not tuple or len(support.proposal_box) != 4
                    or any(type(v) not in (int, float) for v in support.proposal_box)):
                raise ValueError("Invalid external geometry binding")
            detection = detections[support.detection_index]
            if (type(detection) is not Detection or detection.class_id != 39
                    or detection.label != "bottle"
                    or support.proposal_box != detection.box_xyxy):
                raise ValueError("Geometry refers to a different proposal")
            claimed.add(support.detection_index)

    def update(
        self, ref: ObservationRef, detections: tuple[Detection, ...], *,
        scene_valid: bool, supports: tuple[GeometrySupport | None, ...],
    ) -> MultiCrossingFrame:
        """Consume exactly one frame; retain all seeds, including lost ones."""
        if self._closed:
            raise RuntimeError("Crossing composition closed")
        try:
            self._validate(ref, detections, supports)
            association = self._tracker.update(ref, detections, scene_valid=scene_valid)
            results = []
            for link, support, crossing in zip(association.links, supports, self._crossings,
                                               strict=True):
                bounds = None
                if link.detection_index is None:
                    status = link.reason
                elif support is None:
                    status = "geometry_missing"
                elif support.detection_index != link.detection_index:
                    status = "geometry_disagrees"
                elif not support.continuous:
                    status = "geometry_discontinuous"
                else:
                    status = "externally_supported"
                    bounds = support.bounds
                decision = crossing.update(ref, bounds, continuous=bounds is not None)
                results.append(SeedCrossing(link.seed, status, decision))
            return MultiCrossingFrame(association, tuple(results))
        except BaseException:
            self.close()
            raise
