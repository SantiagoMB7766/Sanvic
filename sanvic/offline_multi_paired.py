"""Paired offline replay of two independent association histories."""

from dataclasses import dataclass

from .detection import Detection
from .offline_multi_bottle import BottleFrame, OfflineMultiBottle, _bottles
from .offline_multi_bottle_evaluation import (
    AssociationPlan, AssociationReport, Proposal, ReferenceFrame, _validate, evaluate_associations,
)
from .temporal import ObservationRef


@dataclass(frozen=True, slots=True)
class ReplayBatch:
    ref: ObservationRef
    detections: tuple[Detection, ...]
    scene_valid: bool


@dataclass(frozen=True, slots=True)
class TrackSpan:
    """Duration from explicit seed to last link, including unjudged links."""

    last_link: ObservationRef
    first_loss: ObservationRef | None
    loss_reason: str | None
    linked_ns: int


@dataclass(frozen=True, slots=True)
class SeedComparison:
    seed: int
    baseline: TrackSpan
    motion: TrackSpan
    correct_lost: int
    correct_gained: int
    errors_removed: int
    errors_added: int
    changed_unknown: int


@dataclass(frozen=True, slots=True)
class PairedReport:
    baseline: AssociationReport
    motion: AssociationReport
    seeds: tuple[SeedComparison, ...]
    consensus: AssociationReport
    consensus_seeds: tuple[SeedComparison, ...]


def _consensus(baseline: list[BottleFrame], motion: list[BottleFrame]) -> list[BottleFrame]:
    """Require both histories to support the link, keeping all unused indices."""
    frames = []
    for a, b in zip(baseline, motion, strict=True):
        unused = set(a.unused)
        links = []
        for old, new in zip(a.links, b.links, strict=True):
            if old.detection_index is None:
                links.append(old)
            elif new.detection_index is None:
                unused.add(old.detection_index)
                links.append(new)
            elif old != new:
                # Both histories share the seed and unique-edge rule until
                # first loss. Divergent live proposals violate that invariant.
                raise ValueError("Incompatible live links")
            else:
                links.append(old)
        frames.append(BottleFrame(a.ref, tuple(links), tuple(sorted(unused)), a.duplicates))
    return frames


def _span(initial: ObservationRef, frames: list[BottleFrame], seed: int) -> TrackSpan:
    last = initial
    for frame in frames:
        link = frame.links[seed]
        if link.detection_index is None:
            return TrackSpan(last, frame.ref, link.reason, last.timestamp_ns - initial.timestamp_ns)
        last = frame.ref
    return TrackSpan(last, None, None, last.timestamp_ns - initial.timestamp_ns)


def _compare(references: list[ReferenceFrame], initial: ObservationRef,
             baseline: list[BottleFrame],
             motion: list[BottleFrame], seed: int) -> SeedComparison:
    lost = gained = removed = added = unknown = 0
    for ref, a, b in zip(references, baseline, motion, strict=True):
        old = a.links[seed].detection_index
        new = b.links[seed].detection_index
        if old == new:
            continue
        truth = ref.seeds[seed]
        if truth.state == "unknown":
            unknown += 1
            continue
        if old is not None:
            if old == truth.proposal_index:
                lost += 1
            else:
                removed += 1
        if new is not None:
            if new == truth.proposal_index:
                gained += 1
            else:
                added += 1
    return SeedComparison(seed, _span(initial, baseline, seed),
                          _span(initial, motion, seed), lost, gained,
                          removed, added, unknown)


def compare_motion(
    plan: AssociationPlan, seeds: tuple[Detection, ...],
    batches: tuple[ReplayBatch | None, ...], *, max_shift_px: float,
    duplicate_iou: float, max_gap_ns: int, motion_error_px: float,
) -> PairedReport:
    """Replay one frozen schedule. None denotes a missing batch, not zero bottles.

    Missing slots are omitted from both output streams. The next real update
    observes the index gap. No links or durations are imputed at EOF.
    """
    _validate(plan)
    if (type(seeds) is not tuple or len(seeds) != plan.seed_count
            or type(batches) is not tuple or len(batches) != len(plan.reference)
            or motion_error_px is None):
        raise ValueError("Invalid paired replay")
    # Bind even unused competitor boxes before either history starts.
    references = []
    for frame, batch in zip(plan.reference, batches, strict=True):
        if batch is None:
            continue
        if (type(batch) is not ReplayBatch or type(batch.ref) is not ObservationRef
                or batch.ref != frame.ref or type(batch.scene_valid) is not bool
                or tuple(Proposal(i, box) for i, box in _bottles(batch.detections, plan.grid_size))
                != frame.proposals):
            raise ValueError("Batch differs from frozen proposals")
        references.append(frame)

    def replay(error: float | None) -> list[BottleFrame]:
        tracker = OfflineMultiBottle(
            plan.initial, seeds, grid_size=plan.grid_size, max_shift_px=max_shift_px,
            duplicate_iou=duplicate_iou, max_gap_ns=max_gap_ns, motion_error_px=error,
        )
        try:
            return [tracker.update(batch.ref, batch.detections, scene_valid=batch.scene_valid)
                    for batch in batches if batch is not None]
        finally:
            tracker.close()

    baseline = replay(None)
    motion = replay(motion_error_px)
    consensus = _consensus(baseline, motion)
    return PairedReport(
        evaluate_associations(plan, baseline), evaluate_associations(plan, motion),
        tuple(_compare(references, plan.initial, baseline, motion, i)
              for i in range(plan.seed_count)),
        evaluate_associations(plan, consensus),
        tuple(_compare(references, plan.initial, baseline, consensus, i)
              for i in range(plan.seed_count)),
    )
