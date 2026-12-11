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
