import numpy as np
import pytest

from sanvic.offline_association import OfflineTemplateAssociation
from sanvic.temporal import ObservationRef


PATCH = np.random.default_rng(42).integers(50, 256, (12, 12, 3), dtype=np.uint8)
START = (25, 30, 37, 42)


def scene(*positions):
    frame = np.zeros((90, 100, 3), dtype=np.uint8)
    for x, y in positions:
        frame[y:y+12, x:x+12] = PATCH
    return frame


def start(**changes):
    params = dict(radius=10, distinct_radius=2, max_error=.02,
                  min_separation=.005, min_texture=.03, max_gap_ns=100)
    params.update(changes)
    return OfflineTemplateAssociation(ObservationRef("lab", 0, 0),
                                      scene((25, 30)), START, **params)


def test_translations_with_original_refs_and_input_unchanged():
    model = start()
    for i, (x, y) in enumerate([(27, 31), (31, 29), (34, 30), (32, 34)], 1):
        frame = scene((x, y))
        before = frame.copy()
        ref = ObservationRef("lab", i*10, i)
        result = model.update(ref, frame, scene_valid=True)
        assert result.ref == ref and result.box == (x, y, x+12, y+12)
        assert result.reason == "visual_candidate"
        assert 0 <= result.error < 1e-5 and result.separation >= .005
        np.testing.assert_array_equal(frame, before)


def test_fixed_template_is_private_and_not_aliased():
    frame = scene((25, 30))
    model = OfflineTemplateAssociation(
        ObservationRef("lab", 0, 0), frame, START, radius=10,
        distinct_radius=2, max_error=.02, min_separation=.005,
        min_texture=.03, max_gap_ns=100)
    frame[:] = 0
    assert model.update(ObservationRef("lab", 10, 1),
                        scene((28, 30)), scene_valid=True).box == (28, 30, 40, 42)


@pytest.mark.parametrize("positions,reason", [
    ((), "appearance_mismatch"),
    (((15, 30),), "search_edge"),
    (((19, 30), (31, 30)), "ambiguous_match"),
])
def test_failure_permanently_releases_template(positions, reason):
    model = start()
    result = model.update(ObservationRef("lab", 10, 1),
                          scene(*positions), scene_valid=True)
    assert result.box is None and result.reason == reason
    assert model._template is None
    with pytest.raises(RuntimeError):
        model.update(ObservationRef("lab", 20, 2), scene((25, 30)), scene_valid=True)


@pytest.mark.parametrize("time,index,valid,reason", [
    (0, 1, True, "missing_or_unordered_observation"),
    (10, 2, True, "missing_or_unordered_observation"),
    (101, 1, True, "missing_or_unordered_observation"),
    (10, 1, False, "unknown_scene"),
])
def test_missing_evidence_cannot_be_bridged(time, index, valid, reason):
    model = start()
    result = model.update(ObservationRef("lab", time, index),
                          scene((25, 30)), scene_valid=valid)
    assert result.box is None and result.reason == reason
    assert model._template is None


def test_exact_gap_and_noncontiguous_frame():
    model = start()
    frame = scene((25, 30))[:, ::-1]
    # Reverse twice through a strided backing array to exercise ROI conversion.
    padded = np.zeros((90, 200, 3), dtype=np.uint8)
    padded[:, ::2] = frame[:, ::-1]
    assert model.update(ObservationRef("lab", 100, 1),
                        padded[:, ::2], scene_valid=True).box == START


@pytest.mark.parametrize("ref", [
    ObservationRef("other", 1, 1), ObservationRef("lab", 1, 0),
])
def test_invalid_order_or_session_closes(ref):
    model = start()
    with pytest.raises(ValueError):
        model.update(ref, scene((25, 30)), scene_valid=True)
    assert model._template is None


def test_geometry_change_and_bad_dtype():
    model = start()
    assert model.update(ObservationRef("lab", 10, 1),
                        scene((25, 30))[:80], scene_valid=True).reason == "geometry_changed"
    model = start()
    with pytest.raises(ValueError):
        model.update(ObservationRef("lab", 10, 1),
                     scene((25, 30)).astype(float), scene_valid=True)
    assert model._template is None


@pytest.mark.parametrize("changes", [
    {"radius": 65}, {"radius": True}, {"distinct_radius": 10},
    {"max_error": float("nan")}, {"min_separation": 0},
    {"min_texture": float("inf")}, {"max_gap_ns": 0},
])
def test_invalid_configuration(changes):
    with pytest.raises(ValueError):
        start(**changes)


def test_flat_template_rejected():
    with pytest.raises(ValueError, match="texture"):
        OfflineTemplateAssociation(
            ObservationRef("lab", 0, 0), scene(), START,
            radius=10, distinct_radius=2, max_error=.02,
            min_separation=.005, min_texture=.03, max_gap_ns=100)


def test_close_is_terminal():
    model = start()
    model.close()
    model.close()
    with pytest.raises(RuntimeError):
        model.update(ObservationRef("lab", 10, 1), scene((25, 30)), scene_valid=True)
