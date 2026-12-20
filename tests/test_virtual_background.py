from fractions import Fraction as Q

import numpy as np
import pytest

from tools.virtual_background import BackgroundMask, experiment
from tools.virtual_passage import decide


def test_background_color_texture_and_global_light():
    rng = np.random.default_rng(42)
    background = rng.integers(35, 86, (128, 160, 3), dtype=np.uint8)
    provider = BackgroundMask(background)
    for color in ((180, 50, 175), (18, 180, 90), (165, 165, 20)):
        for shift in (-10, 0, 10):
            for x in range(90, 115):
                image = background.copy()
                image[49:91, x:x+5] = color
                expected = np.zeros((128, 160), np.uint8)
                expected[49:91, x:x+5] = 255
                image = (image.astype(np.int16) + shift).astype(np.uint8)
                status, mask = provider(image)
                assert status == "ok" and np.array_equal(mask, expected)
    assert provider.reference_bytes == 122880


def test_registration_format_empty_and_reference_copy():
    background = np.full((128, 160, 3), 64, np.uint8)
    provider = BackgroundMask(background)
    clean = background.copy()
    background[:] = 0
    status, mask = provider(clean)
    assert status == "ok" and not mask.any()
    clean[95, 103] = 150
    assert provider(clean) == ("registration", None)
    assert provider(np.zeros((10, 10), np.uint8)) == ("format", None)
    with pytest.raises(ValueError):
        BackgroundMask(clean, threshold=0)


def test_provider_opt_in_and_bad_mask():
    dims = (Q(1, 5), Q(2), Q(1, 5))
    frame = np.zeros((128, 160, 3), np.uint8)
    with pytest.raises(ValueError):
        decide([(0, frame)], dimensions=dims, aligned=True, persistent=True,
               luma=True, provider=BackgroundMask(frame))
    result = decide([(0, frame)], dimensions=dims, aligned=True, persistent=True,
                    provider=lambda image: ("ok", None))
    assert result.status == "format"


def test_generated_comparison_and_omissions():
    report = experiment()
    for profile in ("plain", "texture", "light"):
        candidate = report[profile]["background"]
        assert (candidate["clips"], candidate["groups"], candidate["frames"]) == (12, 7, 114)
        assert (candidate["decided"], candidate["matched"], candidate["missed"]) == (5, 4, 3)
        assert (candidate["wrong"], candidate["extra"]) == (0, 0)
        for actual, baseline in zip(candidate["rows"], report["plain"]["exact"]["rows"], strict=True):
            assert actual["status"] == baseline["status"]
            assert actual["passages"] == baseline["passages"]
    distractor = report["distractor"]["background"]
    assert (distractor["decided"], distractor["matched"], distractor["missed"]) == (0, 0, 7)
    assert (distractor["wrong"], distractor["extra"]) == (0, 0)
    assert all(report[p][name]["extra"] == 0 for p in report for name in report[p])
