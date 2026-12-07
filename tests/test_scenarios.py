from dataclasses import asdict

import numpy as np
import pytest

from sanvic.scenarios import Scenario, neural_subset, scenario_frames, scenarios
from sanvic.synthetic import object_scene_reference


def test_default_grid_and_neural_subset_are_fixed_unique_and_bounded():
    cases = scenarios()
    assert len(cases) == 200
    assert len(neural_subset()) == 8
    assert neural_subset() <= {c.session_id for c in cases}
    assert [c.session_id for c in cases] == sorted({c.session_id for c in cases})
    assert {c.phase for c in cases} == set(range(25))
    assert {c.duration_frames for c in cases} == {2, 5, 10, 25}
    assert all(c.onset_frame + c.duration_frames < 100 for c in cases)


@pytest.mark.parametrize(
    "phase,duration,background",
    [
        (-1, 5, "static"),
        (25, 5, "static"),
        (True, 5, "static"),
        (0, 0, "static"),
        (0, 51, "static"),
        (0, True, "static"),
        (0, 5, "unknown"),
    ],
)
def test_invalid_scenario(phase, duration, background):
    with pytest.raises(ValueError):
        Scenario(phase, duration, background)


@pytest.mark.parametrize("background", ["static", "flicker"])
def test_annotation_is_independent_of_predictions_and_matches_frame_boundaries(
    background,
):
    case = Scenario(24, 5, background)
    assert [i for i in range(100) if case.reference(i)] == list(range(34, 39))
    assert case.reference(34) == object_scene_reference("static", 0)
    for index in (-1, 100, True):
        with pytest.raises(ValueError):
            case.reference(index)
    rendered = {}
    for i, (t, image) in enumerate(scenario_frames(case)):
        assert t == i / 25
        if i in (34, 35):
            rendered[i] = image
    assert i == 99
    assert rendered[34].shape == (640, 640, 3)
    assert rendered[34].dtype == np.uint8
    assert rendered[34][200, 320, 2] > rendered[34][200, 320, 0]
    rendered[34][:] = 0
    assert rendered[35].max() > 0
    assert asdict(case) == {"phase": 24, "duration_frames": 5, "background": background}


def test_nuisance_flicker_changes_background_before_target_without_fabricating_labels():
    case = Scenario(0, 5, "flicker")
    frames = {
        i: image for i, (_, image) in enumerate(scenario_frames(case)) if i in (0, 5)
    }
    assert frames[0][0, 0, 0] == 235
    assert frames[5][0, 0, 0] == 190
    assert not case.reference(5)
    assert np.any(frames[0] != frames[5])
