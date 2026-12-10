"""Offline anchor hypotheses, spatial error bounds and explicit geometry gating."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import hypot, isfinite
from typing import Literal

import numpy as np

from .offline_crossing_replay import GeometryObservation
from .offline_geometric import GeometricCandidate, OfflineGeometricAssociation
from .offline_seed import select_seed
from .temporal import MAX_NS, ObservationRef


@dataclass(frozen=True, slots=True)
class AnchorFrame:
    ref: ObservationRef
    frame: np.ndarray
    scene_valid: bool


def seeded_candidates(
    frames: Iterable[AnchorFrame], *, roi: tuple[int, int, int, int],
    patch_size: int, radius: int, distinct_radius: int, max_error: float,
    min_separation: float, min_texture: float, max_gap_ns: int,
    use_padded_correlation: bool = False,
) -> Iterator[GeometricCandidate]:
    """One verified object ROI, one initialization; never recover after loss.

    Emit every scheduled input (including abstentions), not only successes.
    Scene validity and initial object-only ROI are supplied by the caller.
    Output is appearance evidence only, even when the candidate is unique.
    """
    if (type(patch_size) is not int or not 8 <= patch_size <= 64
            or type(radius) is not int or not 2 <= radius <= 32
            or type(distinct_radius) is not int or not 0 <= distinct_radius < radius
            or any(type(v) not in (int, float) or not 0 < v <= 1
                   for v in (max_error, min_separation, min_texture))
            or min_texture < .01 or type(max_gap_ns) is not int
            or not 0 < max_gap_ns <= MAX_NS or type(use_padded_correlation) is not bool):
        raise ValueError("Invalid anchor parameters")
    model = None
    previous = None
    try:
        for row in frames:
            if (type(row) is not AnchorFrame or type(row.ref) is not ObservationRef
                    or type(row.scene_valid) is not bool):
                raise ValueError("Invalid anchor observation")
            ref = row.ref
            if previous is not None and (ref.session_id != previous.session_id
                    or ref.frame_index <= previous.frame_index
                    or ref.timestamp_ns < previous.timestamp_ns):
                raise ValueError("Invalid session or observation order")
            if previous is None:
                seed = (select_seed(row.frame, roi, patch_size=patch_size, radius=radius,
                                    min_texture=min_texture) if row.scene_valid else None)
                candidate = GeometricCandidate(ref, None, "seed_unavailable")
                if seed is not None:
                    try:
                        model = OfflineGeometricAssociation(
                            ref, row.frame, seed.box, radius=radius, distinct_radius=distinct_radius,
                            max_error=max_error, min_separation=min_separation,
                            min_texture=min_texture, max_gap_ns=max_gap_ns,
                            use_padded_correlation=use_padded_correlation,
                        )
                    except ValueError as exc:
                        if str(exc) not in ("Insufficient initial texture", "Insufficient variant texture"):
                            raise
                    else:
                        x, y, _, _ = seed.box
                        candidate = GeometricCandidate(ref, (x+patch_size//2, y+patch_size//2), "seed")
            elif model is None:
                candidate = GeometricCandidate(ref, None, "after_terminal_loss")
            else:
                candidate = model.update(ref, row.frame, scene_valid=row.scene_valid)
                if candidate.center is None:
                    model.close()
                    model = None
            previous = ref
            yield candidate
    finally:
        if model is not None:
            model.close()


@dataclass(frozen=True, slots=True)
class AnchorReference:
    ref: ObservationRef
    state: Literal["visible", "occluded", "absent", "unknown"]
    rectangle: tuple[float, float, float, float] | None = None

    def __post_init__(self) -> None:
        if type(self.ref) is not ObservationRef or self.state not in ("visible", "occluded", "absent", "unknown"):
            raise ValueError("Invalid anchor reference")
        r = self.rectangle
        if self.state == "visible":
            if (type(r) is not tuple or len(r) != 4
                    or any(type(v) not in (int, float) or not isfinite(v) or not 0 <= v <= 1e6 for v in r)
                    or r[0] > r[2] or r[1] > r[3]):
                raise ValueError("Invalid reference rectangle")
        elif r is not None:
            raise ValueError("Only visible anchors have position references")


@dataclass(frozen=True, slots=True)
class AnchorScore:
    outcome: str
    lower_px: float | None = None
    upper_px: float | None = None


def score_anchor(candidate: GeometricCandidate, reference: AnchorReference, *, tolerance_px: float) -> AnchorScore:
    """Exact Euclidean distance bounds to an independently annotated rectangle.

    A rectangle bounds annotation uncertainty; it is not a confidence interval.
    Unknown/occluded/absent cases cannot become localization successes.
    """
    if (type(candidate) is not GeometricCandidate or type(reference) is not AnchorReference
            or candidate.ref != reference.ref or type(tolerance_px) not in (int, float)
            or not isfinite(tolerance_px) or not 0 <= tolerance_px <= 1e6):
        raise ValueError("Invalid anchor score inputs")
    if reference.state != "visible":
        if candidate.center is None:
            return AnchorScore("abstained")
        return AnchorScore("unscored" if reference.state == "unknown" else "unexpected_candidate")
    if candidate.center is None:
        return AnchorScore("omitted")
    if (type(candidate.center) is not tuple or len(candidate.center) != 2
            or any(type(v) is not int or not 0 <= v <= 1e6 for v in candidate.center)):
        raise ValueError("Invalid candidate center")
    x, y = candidate.center
    assert reference.rectangle is not None
    x0, y0, x1, y1 = reference.rectangle
    lower = hypot(max(x0-x, 0, x-x1), max(y0-y, 0, y-y1))
    upper = hypot(max(abs(x-x0), abs(x-x1)), max(abs(y-y0), abs(y-y1)))
    outcome = "within" if upper <= tolerance_px else "outside" if lower > tolerance_px else "indeterminate"
    return AnchorScore(outcome, lower, upper)


@dataclass(frozen=True, slots=True)
class PhysicalEvidence:
    ref: ObservationRef
    bounds: tuple[float, float] | None
    continuous: bool
    contact_verified: bool


def gate_geometry(candidate: GeometricCandidate, evidence: PhysicalEvidence | None) -> GeometryObservation:
    """Gate replay with external physical evidence, never with appearance alone.

    Evidence is a separate input, not the held-out evaluation reference. A
    bound spanning zero must also have independently observed contact; a
    widened positional uncertainty interval cannot manufacture that contact.
    """
    if type(candidate) is not GeometricCandidate:
        raise ValueError("Invalid geometric candidate")
    if evidence is None:
        return GeometryObservation(candidate.ref, None, False)
    if (type(evidence) is not PhysicalEvidence or evidence.ref != candidate.ref
            or type(evidence.continuous) is not bool or type(evidence.contact_verified) is not bool):
        raise ValueError("Invalid external evidence")
    b = evidence.bounds
    if b is not None and (type(b) is not tuple or len(b) != 2
            or any(type(v) not in (int, float) for v in b) or not -1 <= b[0] <= b[1] <= 1):
        raise ValueError("Invalid occupied geometry")
    if (candidate.center is None or candidate.reason not in ("seed", "visual_candidate")
            or b is None or not evidence.continuous or (b[0] <= 0 <= b[1] and not evidence.contact_verified)):
        return GeometryObservation(candidate.ref, None, False)
    return GeometryObservation(candidate.ref, b, True)
