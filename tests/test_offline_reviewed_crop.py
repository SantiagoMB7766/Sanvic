"""Pixel and annotation geometry of explicitly reviewed rectangles."""

import numpy as np
import pytest

from sanvic.object_evaluation import Box
from sanvic.offline_reviewed_crop import ReviewedCrop


def test_all_rectangles_against_pixel_oracle():
    frame = np.arange(4 * 5 * 3, dtype=np.uint8).reshape(4, 5, 3)
    snapshot = frame.copy()
    for top in range(4):
        for bottom in range(top + 1, 5):
            for left in range(5):
                for right in range(left + 1, 6):
                    crop = ReviewedCrop(5, 4, left, top, right, bottom)
                    out = crop.extract(frame)
                    expected = np.array([
                        [snapshot[y, x].tolist() for x in range(left, right)]
                        for y in range(top, bottom)
                    ], dtype=np.uint8)
                    assert out.shape == (crop.height, crop.width, 3)
                    assert np.array_equal(out, expected)
                    assert out.flags.c_contiguous and out.flags.owndata
                    assert out.base is None and not np.shares_memory(out, frame)
                    out[:] = 255
                    assert np.array_equal(frame, snapshot)


@pytest.mark.parametrize("shape", [(2160, 3840), (3840, 2160)])
def test_4k_oriented_source_with_minimal_output(shape):
    height, width = shape
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[-1, -1] = (1, 2, 3)
    crop = ReviewedCrop(width, height, width - 1, height - 1, width, height)
    out = crop.extract(frame)
    assert out.tolist() == [[[1, 2, 3]]]
    assert out.nbytes == 3 and out.base is None


@pytest.mark.parametrize("values", [
    (True, 4, 0, 0, 1, 1), (5, 4, 0.0, 0, 1, 1),
    (0, 4, 0, 0, 1, 1), (3841, 1, 0, 0, 1, 1),
    (3840, 3840, 0, 0, 1, 1), (5, 4, -1, 0, 1, 1),
    (5, 4, 0, 0, 0, 1), (5, 4, 0, 1, 1, 1),
    (5, 4, 0, 0, 6, 1), (5, 4, 0, 0, 1, 5),
])
def test_invalid_rectangles(values):
    with pytest.raises(ValueError):
        ReviewedCrop(*values)


@pytest.mark.parametrize("frame", [
    np.zeros((5, 4, 3), dtype=np.uint8),
    np.zeros((4, 5, 4), dtype=np.uint8),
    np.zeros((4, 5, 3), dtype=np.float32),
    np.zeros((4, 5, 3), dtype=np.uint8)[:, ::-1],
    np.zeros((0, 5, 3), dtype=np.uint8),
    np.zeros((4, 5), dtype=np.uint8),
    None,
])
def test_invalid_frame(frame):
    with pytest.raises(ValueError):
        ReviewedCrop(5, 4, 0, 0, 1, 1).extract(frame)


def test_geometry_matches_pixel_boundaries_and_round_trips():
    crop = ReviewedCrop(3840, 2160, 777, 331, 2021, 1888)
    assert crop.to_source_box(Box(0, 0, 1, 1)) == Box(
        777 / 3840, 331 / 2160, 2021 / 3840, 1888 / 2160)
    for x1, y1, x2, y2 in [(0, 0, 1, 1), (.1, .2, .4, .9), (.8, .7, 1, 1)]:
        box = Box(x1, y1, x2, y2)
        mapped = crop.to_source_box(box)
        values = (mapped.x1, mapped.y1, mapped.x2, mapped.y2)
        expected = ((777 + 1244 * x1) / 3840, (331 + 1557 * y1) / 2160,
                    (777 + 1244 * x2) / 3840, (331 + 1557 * y2) / 2160)
        assert values == pytest.approx(expected, abs=1e-14)
        recovered = crop.to_crop_box(mapped)
        assert (recovered.x1, recovered.y1, recovered.x2, recovered.y2) == pytest.approx(
            (x1, y1, x2, y2), abs=1e-14)


@pytest.mark.parametrize("box", [
    Box(0, .4, .6, .6), Box(.4, 0, .6, .6),
    Box(.4, .4, 1, .6), Box(.4, .4, .6, 1),
    Box(0, 0, .1, .1), None,
])
def test_never_clip_partial_or_outside_boxes(box):
    crop = ReviewedCrop(100, 100, 20, 20, 80, 80)
    with pytest.raises(ValueError):
        crop.to_crop_box(box)


def test_tiny_box_collapse_does_not_invent_geometry():
    crop = ReviewedCrop(3840, 2160, 3000, 2000, 3001, 2001)
    with pytest.raises(ValueError):
        crop.to_source_box(Box(0, 0, 1e-20, 1e-20))
