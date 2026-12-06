import json
import math
import random
from bisect import bisect_left, bisect_right

import pytest

from sanvic.cadence import BurstCadence, BurstSettings


@pytest.mark.parametrize(
    "settings",
    [
        {"baseline_fps": 0},
        {"baseline_fps": 6},
        {"baseline_fps": True},
        {"baseline_fps": float("nan")},
        {"baseline_fps": 2**2000},
        {"peak_fps": float("inf")},
        {"capacity": True},
        {"capacity": 0},
        {"capacity": 9},
        {"burst_seconds": 0},
        {"burst_seconds": 3},
        {"cooldown_seconds": 3601},
        {"motion_threshold": 0},
        {"motion_threshold": 1.1},
        {"max_gap_seconds": 0},
    ],
)
def test_invalid_settings(settings):
    with pytest.raises(ValueError):
        BurstSettings(**settings)


def test_idle_baseline_requires_selected_frames_and_retains_original_cadence():
    cadence = BurstCadence()
    admitted = [i / 25 for i in range(250) if cadence.allow(i / 25, 0, i % 13 == 0)]
    assert admitted == [i / 25 for i in range(0, 250, 26)]
    assert cadence.burst_admissions == cadence.triggered_windows == 0


def test_onset_burst_can_admit_an_unselected_frame_but_cannot_spend_unlimited_tokens():
    cadence = BurstCadence()
    assert cadence.allow(0, 0, True)
    assert not cadence.allow(0.1, 0.01, False)  # Peak spacing still applies.
    assert cadence.allow(0.2, 0.01, False)
    assert not cadence.allow(0.4, 0.01, False)  # Not enough shared credit.
    assert not cadence.allow(0.5, 0.01, False)  # Half-open window ended at .5.
    assert not cadence.allow(0.7, 0.01, False)
    assert cadence.triggered_windows == 1
    assert cadence.baseline_admissions == cadence.burst_admissions == 1
    assert cadence.budget_rejections > 0


def test_cooldown_does_not_retrigger_persistent_motion_when_it_expires():
    cadence = BurstCadence()
    assert cadence.allow(0, 1, False)
    assert not cadence.allow(0.4, 0, False)
    assert not cadence.allow(1.99, 1, False)
    assert not cadence.allow(2, 1, False)
    assert not cadence.allow(2.01, 0, False)
    assert cadence.allow(2.04, 1, False)
    assert cadence.triggered_windows == 2
    assert cadence.cooldown_rejections == 1


def test_gap_closes_the_old_window_and_a_new_onset_requires_cooldown():
    cadence = BurstCadence(BurstSettings(burst_seconds=2, cooldown_seconds=3))
    assert cadence.allow(0, 1, False)
    assert not cadence.allow(1.1, 0, False)  # No stale window after a capture gap.
    assert cadence.allow(3.1, 1, False)
    assert cadence.observation_gaps == 2
    assert cadence.triggered_windows == 2


def test_duplicate_time_uses_first_motion_observation_and_spends_no_credit():
    cadence = BurstCadence()
    assert not cadence.allow(0, 0, False)
    assert not cadence.allow(0, 1, False)
    assert cadence.allow(0.01, 1, False)
    assert cadence.triggered_windows == 1
    assert cadence.observed_frames == 2
    assert cadence.duplicate_frames == 1


@pytest.mark.parametrize(
    "values",
    [
        (0.5, 0, True),
        (float("nan"), 0, True),
        (float("inf"), 0, True),
        (2**2000, 0, True),
        (2, float("nan"), True),
        (2, -1, True),
        (2, 1.1, True),
        (2, 0, 1),
        (True, 0, True),
    ],
)
def test_invalid_observation_preserves_all_state(values):
    cadence = BurstCadence()
    cadence.allow(1, 0, True)
    before = vars(cadence).copy()
    with pytest.raises(ValueError):
        cadence.allow(*values)
    assert vars(cadence) == before


@pytest.mark.parametrize("pattern", ["continuous", "oscillating", "random"])
def test_long_run_and_subintervals_obey_shared_budget_and_peak_spacing(pattern):
    cadence = BurstCadence()
    rng = random.Random(92)
    admitted = []
    for i in range(7500):
        motion = (
            1
            if pattern == "continuous"
            else (i % 2 if pattern == "oscillating" else rng.randrange(2))
        )
        if cadence.allow(i / 25, motion, i % 3 == 0):
            admitted.append(i / 25)
    cfg = cadence.settings
    assert all(b - a >= 1 / cfg.peak_fps - 1e-9 for a, b in zip(admitted, admitted[1:]))
    for start in admitted:
        for duration in (0.2, 1, 2.5, 10, 120):
            count = bisect_right(admitted, start + duration) - bisect_left(
                admitted, start
            )
            assert count <= cfg.capacity + cfg.baseline_fps * duration + 1e-8
    assert len(admitted) <= cfg.capacity + cfg.baseline_fps * (7499 / 25) + 1e-8
    if pattern == "continuous":
        assert cadence.triggered_windows == 1
    else:
        assert cadence.cooldown_rejections > 0
    assert 0 <= cadence.summary()["tokens_remaining"] <= cfg.capacity


def test_huge_gap_saturates_credit_without_nonfinite_state():
    cadence = BurstCadence(BurstSettings(baseline_fps=5))
    assert cadence.allow(0, 0, True)
    assert cadence.allow(1e308, 1, True)
    assert math.isfinite(cadence.summary()["tokens_remaining"])
    json.dumps(cadence.summary(), allow_nan=False)
