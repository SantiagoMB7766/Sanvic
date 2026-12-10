import numpy as np
import pytest

from sanvic.offline_anchor_evaluation import (
    AnchorFrame, AnchorReference, PhysicalEvidence, gate_geometry, score_anchor, seeded_candidates,
)
from sanvic.offline_geometric import GeometricCandidate
from sanvic.temporal import ObservationRef


def ref(i=0):
    return ObservationRef("s", i*40_000_000, i)


def candidate(center=(10, 10), i=0):
    return GeometricCandidate(ref(i), center, "visual_candidate")


@pytest.mark.parametrize("center,rectangle,outcome,lower,upper", [
    ((10, 10), (10, 10, 10, 10), "within", 0, 0),
    ((10, 10), (7, 6, 13, 14), "within", 0, 5),
    ((10, 10), (16, 10, 18, 12), "indeterminate", 6, 68**.5),
    ((10, 10), (17, 10, 19, 10), "outside", 7, 9),
])
def test_bounds(center, rectangle, outcome, lower, upper):
    score = score_anchor(candidate(center), AnchorReference(ref(), "visible", rectangle), tolerance_px=6)
    assert score.outcome == outcome
    assert score.lower_px == pytest.approx(lower)
    assert score.upper_px == pytest.approx(upper)


@pytest.mark.parametrize("state,center,expected", [
    ("visible", None, "omitted"), ("absent", (10, 10), "unexpected_candidate"),
    ("occluded", (10, 10), "unexpected_candidate"), ("unknown", (10, 10), "unscored"),
    ("occluded", None, "abstained"),
])
def test_unknown_and_omissions(state, center, expected):
    rectangle = (9, 9, 11, 11) if state == "visible" else None
    assert score_anchor(candidate(center), AnchorReference(ref(), state, rectangle), tolerance_px=6).outcome == expected


def test_reject_reference_mismatch_and_invalid_bounds():
    with pytest.raises(ValueError):
        score_anchor(candidate(), AnchorReference(ref(1), "visible", (0, 0, 1, 1)), tolerance_px=6)
    with pytest.raises(ValueError):
        AnchorReference(ref(), "visible", (0, 0, float("nan"), 1))


def test_gate_requires_independent_contact_and_continuity():
    assert not gate_geometry(candidate(), None).continuous
    assert not gate_geometry(candidate(), PhysicalEvidence(ref(), (-.2, .2), True, False)).continuous
    assert not gate_geometry(candidate(), PhysicalEvidence(ref(), (-.2, .2), False, True)).continuous
    assert not gate_geometry(candidate(None), PhysicalEvidence(ref(), (-.2, .2), True, True)).continuous
    assert gate_geometry(candidate(), PhysicalEvidence(ref(), (-.2, .2), True, True)).bounds == (-.2, .2)
    with pytest.raises(ValueError):
        gate_geometry(candidate(), PhysicalEvidence(ref(1), (-.2, .2), True, True))


def run(frames):
    return list(seeded_candidates(frames, roi=(50, 50, 74, 74), patch_size=24, radius=12,
                                  distinct_radius=3, max_error=.12, min_separation=.03,
                                  min_texture=.025, max_gap_ns=100_000_000, use_padded_correlation=True))


def scene():
    f = np.full((128, 128, 3), 110, np.uint8)
    f[50:74, 50:74] = np.random.default_rng(42).integers(0, 256, (24, 24, 3), dtype=np.uint8)
    return f


def test_seed_translation_and_terminal_loss():
    frame = scene()
    moved = np.roll(frame, 3, axis=1)
    rows = run(AnchorFrame(ref(i), f, valid) for i, (f, valid) in enumerate(
        [(frame, True), (moved, True), (moved, False), (frame, True)]))
    assert rows[0].center == (62, 62)
    assert rows[1].center == (65, 62)
    assert [r.reason for r in rows[2:]] == ["unknown_scene", "after_terminal_loss"]
    assert all(r.center is None for r in rows[2:])


def test_no_reseed_after_invalid_initial_scene():
    frame = scene()
    rows = run([AnchorFrame(ref(0), frame, False), AnchorFrame(ref(1), frame, True)])
    assert [r.reason for r in rows] == ["seed_unavailable", "after_terminal_loss"]


def test_gap_is_retained():
    frame = scene()
    rows = run([AnchorFrame(ref(0), frame, True), AnchorFrame(ref(2), frame, True)])
    assert rows[1].reason == "missing_or_unordered_observation"
