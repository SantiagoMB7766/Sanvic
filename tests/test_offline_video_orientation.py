import numpy as np
import pytest

from sanvic.offline_video_orientation import orient_bgr, rotation_ccw


def display(angle, width, height, translated=False):
    a, b, c, d = {0: (1, 0, 0, 1), -90: (0, 1, -1, 0),
                  180: (-1, 0, 0, -1), 90: (0, -1, 1, 0)}[angle]
    x, y = {0: (0, 0), -90: (height, 0), 180: (width, height), 90: (0, width)}[angle]
    return (a*65536, b*65536, 0, c*65536, d*65536, 0,
            x*65536 if translated else 0, y*65536 if translated else 0, 1073741824)


def scalar_reference(frame, angle):
    h, w, _ = frame.shape
    out = np.empty((w, h, 3) if abs(angle) == 90 else frame.shape, dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            yy, xx = {0: (y, x), -90: (x, h-1-y),
                      180: (h-1-y, w-1-x), 90: (w-1-x, y)}[angle]
            out[yy, xx] = frame[y, x]
    return out


@pytest.mark.parametrize("angle", [0, -90, 180, 90])
@pytest.mark.parametrize("translated", [False, True])
def test_exhaustive_small_shapes_against_pixel_coordinate_oracle(angle, translated):
    for h in range(1, 9):
        for w in range(1, 10):
            frame = (np.arange(h*w*3) % 256).astype(np.uint8).reshape(h, w, 3)
            before = frame.copy()
            matrix = display(angle, w, h, translated)
            assert rotation_ccw(matrix, w, h) == angle
            out = orient_bgr(frame, matrix)
            assert np.array_equal(out, scalar_reference(frame, angle))
            assert np.array_equal(frame, before)
            assert out.flags.c_contiguous and out.flags.owndata
            assert not np.shares_memory(out, frame)
            out.fill(0)
            assert np.array_equal(frame, before)


def test_four_turns_and_half_turn_are_exact():
    source = np.random.default_rng(42).integers(0, 256, (23, 41, 3), dtype=np.uint8)
    out = source
    for _ in range(4):
        out = orient_bgr(out, display(-90, out.shape[1], out.shape[0], True))
    assert np.array_equal(out, source)
    half = orient_bgr(source, display(180, 41, 23, True))
    assert np.array_equal(orient_bgr(half, display(180, 41, 23)), source)


@pytest.mark.parametrize("index,value", [
    (0, 65537), (1, 1), (2, 1), (3, 1), (4, -65536), (5, 1),
    (6, 1), (7, 1), (8, 1073741823), (0, True), (8, float(1073741824)),
])
def test_matrix_drift_shear_perspective_reflection_translation_and_types(index, value):
    matrix = list(display(0, 5, 3))
    matrix[index] = value
    with pytest.raises(ValueError):
        rotation_ccw(tuple(matrix), 5, 3)


def test_translation_depends_on_actual_dimensions():
    matrix = display(-90, 3840, 2160, True)
    assert matrix[6] == 141557760
    assert rotation_ccw(matrix, 3840, 2160) == -90
    with pytest.raises(ValueError, match="translation"):
        rotation_ccw(matrix, 3840, 2159)
    # Do not silently drop an arbitrary pan when the angle itself is valid.
    changed = (*matrix[:6], matrix[6]-65536, 0, matrix[8])
    with pytest.raises(ValueError, match="translation"):
        rotation_ccw(changed, 3840, 2160)


@pytest.mark.parametrize("matrix", [None, (), (1,)*8, [65536, 0, 0, 0, 65536, 0, 0, 0, 1073741824]])
def test_missing_or_noncanonical_matrix_rejected(matrix):
    with pytest.raises(ValueError):
        rotation_ccw(matrix, 5, 3)


@pytest.mark.parametrize("width,height", [(0, 3), (5, 0), (3841, 1), (1, 3841),
                                        (3000, 3000), (True, 3), (5, 3.0)])
def test_dimension_budget(width, height):
    with pytest.raises(ValueError):
        rotation_ccw(display(0, 5, 3), width, height)


@pytest.mark.parametrize("frame", [
    None, np.zeros((3, 5), np.uint8), np.zeros((3, 5, 4), np.uint8),
    np.zeros((3, 5, 3), np.float32), np.zeros((3, 5, 3), np.uint8)[:, ::-1],
    np.empty((0, 5, 3), np.uint8),
])
def test_invalid_bgr_inputs(frame):
    with pytest.raises(ValueError):
        orient_bgr(frame, display(0, 5, 3))
