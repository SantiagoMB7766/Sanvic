import numpy as np
import pytest

from sanvic.offline_color_geometry import project_color


PROFILE = dict(hue=(90, 135), saturation_min=80, value_min=40,
               min_area=4, max_area=500, boundary_x=30, scale_px=30,
               padding_px=1)


def frame():
    return np.zeros((40, 60, 3), dtype=np.uint8)


def test_projection_and_input_unchanged():
    image = frame()
    image[10:20, 33:43] = (255, 0, 0)
    image[10:20, 5:15] = (0, 0, 255)
    before = image.copy()
    result = project_color(image, **PROFILE)
    assert result.bounds == (2/30, 14/30)
    assert result.area_px == 100
    assert result.reason == 'image_hypothesis'
    assert np.array_equal(image, before)


def test_contact_is_only_image_projection():
    image = frame()
    image[10:20, 28:32] = (255, 0, 0)
    result = project_color(image, **PROFILE)
    assert result.bounds == (-3/30, 3/30)
    assert result.reason == 'image_hypothesis'
    assert not hasattr(result, 'contact_verified')
    assert not hasattr(result, 'continuous')


def test_no_component_or_noise():
    image = frame()
    image[10, 10] = (255, 0, 0)
    assert project_color(image, **PROFILE).reason == 'no_component'


def test_multiple_components_abstain():
    image = frame()
    image[10:20, 10:20] = (255, 0, 0)
    image[10:20, 40:50] = (255, 0, 0)
    result = project_color(image, **PROFILE)
    assert result.bounds is None
    assert result.reason == 'ambiguous_components'


@pytest.mark.parametrize('region', [(slice(1, 8), slice(10, 20)),
                                  (slice(10, 20), slice(50, 59))])
def test_padding_reaches_border(region):
    image = frame()
    image[region] = (255, 0, 0)
    result = project_color(image, **PROFILE)
    assert result.bounds is None
    assert result.reason == 'border'


def test_area_limit():
    image = frame()
    image[5:35, 10:40] = (255, 0, 0)
    result = project_color(image, **PROFILE)
    assert result.bounds is None
    assert result.reason == 'area_limit'


@pytest.mark.parametrize('change', [dict(hue=(135, 90)), dict(hue=(90, 180)),
                                    dict(saturation_min=0), dict(value_min=True),
                                    dict(min_area=501), dict(boundary_x=0),
                                    dict(scale_px=float('nan')), dict(scale_px=29),
                                    dict(padding_px=33)])
def test_invalid_profile(change):
    with pytest.raises(ValueError):
        project_color(frame(), **(PROFILE | change))


@pytest.mark.parametrize('image', [np.zeros((3, 3, 3), np.float32),
                                   np.zeros((3, 3), np.uint8),
                                   np.zeros((1000, 1000, 3), np.uint8)])
def test_invalid_frame(image):
    with pytest.raises(ValueError):
        project_color(image, **PROFILE)


def test_exact_sparse_crop_parity():
    import cv2

    rng = np.random.default_rng(42)
    for _ in range(250):
        image = frame()
        for _ in range(int(rng.integers(0, 12))):
            x, y = int(rng.integers(0, 60)), int(rng.integers(0, 40))
            w, h = int(rng.integers(1, 21)), int(rng.integers(1, 21))
            image[y:y+h, x:x+w] = (255, 0, 0)
        mask = cv2.inRange(cv2.cvtColor(image, cv2.COLOR_BGR2HSV),
                           (90, 80, 40), (135, 255, 255))
        _, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        eligible = stats[1:][stats[1:, cv2.CC_STAT_AREA] >= 4]
        if len(eligible) != 1:
            expected = (None, 'no_component' if not len(eligible) else 'ambiguous_components', None)
        else:
            x, y, w, h, area = (int(v) for v in eligible[0])
            if area > 500:
                expected = (None, 'area_limit', area)
            elif x-1 <= 0 or y-1 <= 0 or x+w+1 >= 60 or y+h+1 >= 40:
                expected = (None, 'border', area)
            else:
                expected = (((x-1-30)/30, (x+w+1-30)/30), 'image_hypothesis', area)
        result = project_color(image, **PROFILE)
        assert (result.bounds, result.reason, result.area_px) == expected


def test_far_distractor_is_not_cropped_out():
    image = frame()
    image[4:8, 4:8] = (255, 0, 0)
    image[20:32, 47:56] = (255, 0, 0)
    assert project_color(image, **PROFILE).reason == 'ambiguous_components'
