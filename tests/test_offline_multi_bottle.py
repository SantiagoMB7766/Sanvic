from itertools import permutations

import pytest

from sanvic.detection import Detection
from sanvic.offline_multi_bottle import OfflineMultiBottle
from sanvic.temporal import ObservationRef


def bottle(x, y=10, score=.8):
    return Detection(39, "bottle", score, (x, y, x+10, y+10))


def lab(*seeds, **changes):
    profile = dict(grid_size=(200, 200), max_shift_px=12, duplicate_iou=.5, max_gap_ns=100)
    profile.update(changes)
    return OfflineMultiBottle(ObservationRef("lab", 0, 0), seeds, **profile)


def step(model, *detections, index=1, ns=10, valid=True):
    return model.update(ObservationRef("lab", ns, index), detections, scene_valid=valid)


def test_same_batch_order_independent_and_no_automatic_new_seed():
    incoming = (bottle(12), bottle(72), bottle(130), Detection(0, "person", .9, (0, 0, 30, 30)))
    for detections in permutations(incoming):
        result = step(lab(bottle(10), bottle(70)), *detections)
        assert [x.box for x in result.links] == [incoming[0].box_xyxy, incoming[1].box_xyxy]
        assert [detections[x.detection_index] for x in result.links] == list(incoming[:2])
        assert result.unused == (detections.index(incoming[2]),)
        assert not result.duplicates


def test_competing_tracks_and_separate_survivor():
    model = lab(bottle(10), bottle(30), bottle(100))
    result = step(model, bottle(20), bottle(102))
    assert [x.reason for x in result.links] == ["ambiguous_assignment", "ambiguous_assignment", "visual_candidate"]
    assert result.unused == (0,)
    result = step(model, bottle(10), bottle(30), bottle(104), index=2, ns=20)
    assert [x.reason for x in result.links] == ["lost", "lost", "visual_candidate"]
    assert result.unused == (0, 1)


def test_no_greedy_elimination_or_confidence_tie_break():
    result = step(lab(bottle(10), bottle(30)), bottle(10, score=.99), bottle(20, score=.01))
    assert all(x.box is None and x.reason == "ambiguous_assignment" for x in result.links)
    assert result.unused == (0, 1)


def test_duplicate_outside_motion_gate_still_blocks_link():
    result = step(lab(bottle(10), bottle(100), max_shift_px=2),
                  bottle(12), bottle(13), bottle(101))
    assert [x.reason for x in result.links] == ["duplicate_detection", "visual_candidate"]
    assert result.duplicates == (0, 1)
    assert result.unused == (0, 1)


def test_individual_exit_never_reacquires():
    model = lab(bottle(10), bottle(70))
    assert [x.reason for x in step(model, bottle(72)).links] == ["no_candidate", "visual_candidate"]
    result = step(model, bottle(10), bottle(74), index=2, ns=20)
    assert [x.reason for x in result.links] == ["lost", "visual_candidate"]
    assert result.unused == (0,)


@pytest.mark.parametrize("changes,reason", [
    ({"index": 2}, "gap"), ({"ns": 0}, "gap"), ({"ns": 101}, "gap"),
    ({"valid": False}, "unknown_scene"),
])
def test_gap_and_invalid_scene_terminate_all(changes, reason):
    model = lab(bottle(10), bottle(70))
    result = step(model, bottle(12), bottle(72), **changes)
    assert [x.reason for x in result.links] == [reason, reason]
    assert result.unused == (0, 1)


@pytest.mark.parametrize("bad", [
    Detection(39, "bottle", True, (10, 10, 20, 20)),
    Detection(39, "bottle", .8, (True, 10, 20, 20)),
    Detection(39, "bottle", .8, (0, 0, 10**400, 20)),
    Detection(39, "bottle", .8, (0, 0, 5e-324, 5e-324)),
    Detection(39, "cup", .8, (10, 10, 20, 20)),
    Detection(41, "bottle", .8, (10, 10, 20, 20)),
])
def test_invalid_detection_fails_closed(bad):
    model = lab(bottle(10))
    with pytest.raises(ValueError):
        step(model, bad)
    with pytest.raises(RuntimeError):
        step(model, bottle(10))


@pytest.mark.parametrize("changes", [
    {"max_shift_px": True}, {"duplicate_iou": 0}, {"max_gap_ns": 0},
    {"grid_size": (10**400, 100)}, {"grid_size": (True, 100)},
])
def test_invalid_profile(changes):
    with pytest.raises(ValueError):
        lab(bottle(10), **changes)


def test_duplicate_seed_and_session_violation():
    with pytest.raises(ValueError):
        lab(bottle(10), bottle(11))
    model = lab(bottle(10))
    with pytest.raises(ValueError):
        model.update(ObservationRef("other", 10, 1), (bottle(10),), scene_valid=True)
    with pytest.raises(RuntimeError):
        step(model, bottle(10))


def test_exact_bounds_and_close():
    model = lab(bottle(10), max_shift_px=12)
    assert step(model, bottle(22), ns=100).links[0].box == bottle(22).box_xyxy
    model.close()
    model.close()
    with pytest.raises(RuntimeError):
        step(model, bottle(22), index=2, ns=110)

def test_motion_veto_rejects_reversal_without_affecting_other_seed():
    baseline = lab(bottle(10), bottle(100))
    motion = lab(bottle(10), bottle(100), motion_error_px=2)
    for model in (baseline, motion):
        assert [x.reason for x in step(model, bottle(18), bottle(104)).links] == [
            "visual_candidate", "visual_candidate",
        ]
    batch = (bottle(11), bottle(108))
    a = step(baseline, *batch, index=2, ns=20)
    b = step(motion, *batch, index=2, ns=20)
    assert [x.reason for x in a.links] == ["visual_candidate", "visual_candidate"]
    assert [x.reason for x in b.links] == ["motion_inconsistent", "visual_candidate"]
    assert b.unused == (0,)
    recovered = step(motion, bottle(34), bottle(112), index=3, ns=30)
    assert [x.reason for x in recovered.links] == ["lost", "visual_candidate"]


@pytest.mark.parametrize("next_dt,next_x", [(5, 16), (10, 18), (15, 20), (20, 22)])
def test_motion_uses_native_clock_and_includes_ratio_boundaries(next_dt, next_x):
    model = lab(bottle(10), motion_error_px=0)
    assert step(model, bottle(14)).links[0].reason == "visual_candidate"
    result = step(model, bottle(next_x), index=2, ns=10+next_dt)
    assert result.links[0].reason == "visual_candidate"


@pytest.mark.parametrize("next_dt", [4, 21])
def test_unreliable_motion_clock_abstains_and_does_not_reactivate(next_dt):
    model = lab(bottle(10), motion_error_px=3)
    step(model, bottle(14))
    assert step(model, bottle(18), index=2, ns=10+next_dt).links[0].reason == "motion_clock_uncertain"
    assert step(model, bottle(22), index=3, ns=20+next_dt).links[0].reason == "lost"


def test_motion_cannot_prune_competing_edges_even_if_one_fits():
    model = lab(bottle(10), motion_error_px=1)
    step(model, bottle(14))
    result = step(model, bottle(18), bottle(6), index=2, ns=20)
    assert result.links[0].reason == "ambiguous_assignment"
    assert result.unused == (0, 1)


def test_motion_cannot_override_duplicate_gate():
    model = lab(bottle(10), max_shift_px=2, motion_error_px=0)
    step(model, bottle(12))
    result = step(model, bottle(14), bottle(15), index=2, ns=20)
    assert result.links[0].reason == "duplicate_detection"
    assert result.duplicates == (0, 1)


def test_motion_cannot_force_an_edge_outside_displacement_gate():
    model = lab(bottle(10), max_shift_px=5, motion_error_px=0)
    step(model, bottle(14))
    result = step(model, bottle(22), index=2, ns=30)
    assert result.links[0].reason == "no_candidate"


def test_motion_checks_box_extent_not_only_center():
    model = lab(bottle(10), motion_error_px=1)
    step(model, bottle(14))
    changed = Detection(39, "bottle", .8, (16, 8, 30, 22))
    assert step(model, changed, index=2, ns=20).links[0].reason == "motion_inconsistent"


def test_motion_residual_boundary_is_inclusive():
    for x, expected in ((20, "visual_candidate"), (21, "motion_inconsistent")):
        model = lab(bottle(10), motion_error_px=2)
        step(model, bottle(14))
        assert step(model, bottle(x), index=2, ns=20).links[0].reason == expected


@pytest.mark.parametrize("error", [True, -1, float("nan"), float("inf"), 201, "2"])
def test_invalid_motion_error(error):
    with pytest.raises(ValueError):
        lab(bottle(10), motion_error_px=error)


def test_motion_disabled_explicitly_preserves_default_and_permutation():
    batches = ((bottle(14), bottle(104)), (bottle(11), bottle(108)))
    default = lab(bottle(10), bottle(100))
    disabled = lab(bottle(10), bottle(100), motion_error_px=None)
    for i, batch in enumerate(batches, 1):
        assert step(default, *batch, index=i, ns=i*10) == step(disabled, *batch, index=i, ns=i*10)
    for first in permutations(batches[0]):
        for second in permutations(batches[1]):
            model = lab(bottle(10), bottle(100), motion_error_px=2)
            step(model, *first)
            result = step(model, *second, index=2, ns=20)
            assert result.links[0].reason == "motion_inconsistent"
            assert result.links[1].box == bottle(108).box_xyxy
            assert second[result.unused[0]] == bottle(11)

def test_motion_subpixel_rounding_cannot_turn_outlier_into_tie():
    def at(x):
        return Detection(39, "bottle", .8, (x, 10, 80, 20))

    model = lab(at(51.38690933214631), motion_error_px=1.4208847575931052)
    assert step(model, at(51.12443562859387), ns=97).links[0].reason == "visual_candidate"
    result = step(model, at(52.318023570739506), index=2, ns=181)
    assert result.links[0].reason == "motion_inconsistent"


def test_motion_exact_binary_fraction_boundary():
    model = lab(bottle(10.125), motion_error_px=.25)
    step(model, bottle(10.25), ns=8)
    result = step(model, bottle(10.6875), index=2, ns=20)
    assert result.links[0].reason == "visual_candidate"
