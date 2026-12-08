import pytest
import cv2
import numpy as np
from unittest.mock import patch
from sanvic.buffer import RingBuffer
from sanvic.engine import Engine, Settings
from sanvic.engine import _compensated_motion
from sanvic.synthetic import frames


def test_byte_limit_and_eviction():
    b = RingBuffer(10, 6)
    b.append(0, b"abc")
    b.append(1, b"def")
    b.append(2, b"g")
    assert b.bytes_used == 4 and len(b) == 2
    assert not b.append(3, b"1234567")
    assert b.bytes_used == 4


def test_time_expiry_without_new_frame():
    b = RingBuffer(2, 100)
    b.append(0, b"abc")
    b.expire(3)
    assert len(b) == 0 and b.bytes_used == 0


def test_item_limit():
    b = RingBuffer(10, 100, max_items=2)
    for i in range(5):
        b.append(i, b"x")
    assert len(b) == 2 and b.bytes_used == 2


def test_invalid_time():
    b = RingBuffer(10, 100)
    b.append(1, b"a")
    with pytest.raises(ValueError):
        b.append(0, b"b")
    with pytest.raises(ValueError):
        b.expire(float("nan"))


def test_invalid_settings():
    with pytest.raises(ValueError):
        Settings(idle_fps=20, active_fps=10)


def test_adaptive_sampling():
    e = Engine(Settings())
    for t, f in frames(24):
        e.process(f, t)
    s = e.stats()
    assert s["input_frames"] == 600
    assert 0 < s["active_frames"] < 600
    assert 0 < s["sampled_frames"] < 600
    assert s["peak_buffer_payload_bytes"] <= e.cfg.buffer_bytes


def test_long_stream_bounded():
    e = Engine(Settings(buffer_bytes=20_000))
    for t, f in frames(60):
        e.process(f, t)
        assert e.buffer.bytes_used <= 20_000
    assert e.stats()["peak_buffer_payload_bytes"] <= 20_000


@pytest.mark.parametrize("name", ["width", "height", "buffer_bytes", "jpeg_quality"])
@pytest.mark.parametrize("value", [True, 1.5, float("nan"), float("inf")])
def test_integer_settings_reject_nonintegers(name, value):
    with pytest.raises(ValueError):
        Settings(**{name: value})


@pytest.mark.parametrize("name", ["width", "height"])
@pytest.mark.parametrize("value", [0, 63, 4097])
def test_preprocessing_dimensions_are_bounded(name, value):
    with pytest.raises(ValueError):
        Settings(**{name: value})


@pytest.mark.parametrize(
    "shape", [(1600, 16, 3), (16, 1600, 3), (1, 5000, 3), (5000, 1, 3), (10, 10, 3)]
)
def test_both_axes_bounded_without_upscaling(shape):
    engine = Engine(Settings(width=128, height=64))
    engine.process(np.zeros(shape, dtype=np.uint8), 0)
    height, width = engine.previous.shape
    assert 1 <= height <= min(64, shape[0])
    assert 1 <= width <= min(128, shape[1])


@pytest.mark.parametrize(
    "frame",
    [
        None,
        np.zeros((0, 3, 3), dtype=np.uint8),
        np.zeros((3, 0, 3), dtype=np.uint8),
        np.zeros((3, 3), dtype=np.uint8),
        np.zeros((3, 3, 4), dtype=np.uint8),
        np.zeros((3, 3, 3), dtype=np.float32),
    ],
)
def test_bad_frame_preserves_stream_state(frame):
    engine = Engine(Settings())
    valid = np.zeros((10, 10, 3), dtype=np.uint8)
    engine.process(valid, 0)
    before = engine.stats()
    with pytest.raises(ValueError):
        engine.process(frame, 20)
    assert engine.stats() == before
    assert len(engine.buffer) == 1
    engine.process(valid, 0.1)


def test_preprocessing_error_preserves_stream_state():
    engine = Engine(Settings())
    frame = np.zeros((400, 400, 3), dtype=np.uint8)
    with patch("sanvic.engine.cv2.resize", side_effect=cv2.error("simulated error")):
        with pytest.raises(cv2.error):
            engine.process(frame, 5)
    assert engine.frames == 0
    engine.process(frame, 0)


def test_negative_time_rejected():
    engine = Engine(Settings())
    with pytest.raises(ValueError):
        engine.process(np.zeros((10, 10, 3), dtype=np.uint8), -1)
    assert engine.frames == 0


@pytest.mark.parametrize("shape", [(1, 320), (33, 63), (511, 65), (320, 320)])
@pytest.mark.parametrize("change", [-200, -35, 35, 200])
def test_compensation_uses_bounded_signed_grid_without_byte_overflow(shape, change):
    before = np.full(shape, 220 if change < 0 else 20, dtype=np.uint8)
    after = np.full(shape, int(before[0, 0]) + change, dtype=np.uint8)
    subtract = np.subtract
    with patch("sanvic.engine.np.subtract", wraps=subtract) as difference:
        motion, shift = _compensated_motion(after, before)
    assert difference.call_args.args[0].size <= 1024
    assert difference.call_args.kwargs["dtype"] == np.int16
    assert shift == change and motion == 0


def test_compensation_preserves_local_change_and_exposes_majority_assumption():
    before = np.full((32, 32), 100, dtype=np.uint8)
    after = np.full_like(before, 135)
    after[8:16, 8:16] = 200
    motion, shift = _compensated_motion(after, before)
    assert shift == 35 and motion == 64 / 1024
    # A dominant foreground can be mistaken for a global brightness shift.
    after = np.full_like(before, 200)
    after[:4, :] = 100
    motion, shift = _compensated_motion(after, before)
    assert shift == 100 and motion == 128 / 1024


@pytest.mark.parametrize(
    "kwargs",
    [
        {"compensate_illumination": 1},
        {"compensate_illumination": None},
        *(
            {"max_gap_seconds": value}
            for value in (0, -1, True, float("nan"), float("inf"), 3601, 10**400)
        ),
    ],
)
def test_invalid_motion_controls(kwargs):
    with pytest.raises(ValueError):
        Settings(**kwargs)


def test_gap_resets_comparison_and_prior_activity_without_dropping_buffer_contract():
    engine = Engine(Settings(max_gap_seconds=0.1))
    dark = np.zeros((32, 32, 3), dtype=np.uint8)
    light = np.full_like(dark, 200)
    engine.process(dark, 0)
    assert engine.process(light, 0.04)["active"]
    status = engine.process(dark, 0.2)
    assert status["observation_gap"] and status["motion"] == 0 and not status["active"]
    assert engine.stats()["gap_resets"] == 1
    assert not engine.process(dark, 0.24)["observation_gap"]


def test_compensation_failure_preserves_temporal_state():
    engine = Engine(Settings(compensate_illumination=True))
    frame = np.zeros((32, 32, 3), dtype=np.uint8)
    engine.process(frame, 0)
    before = engine.stats()
    with patch(
        "sanvic.engine._compensated_motion", side_effect=cv2.error("test failure")
    ):
        with pytest.raises(cv2.error):
            engine.process(frame, 10)
    assert before == engine.stats() and engine.last_time == 0
    engine.process(frame, 0.04)


@pytest.mark.parametrize("name", ["idle_fps", "active_fps", "motion_threshold",
                                  "hold_seconds", "buffer_seconds"])
@pytest.mark.parametrize("value", [True, "1", None, float("nan"), 10**400])
def test_invalid_real_settings(name, value):
    with pytest.raises(ValueError):
        Settings(**{name: value})


@pytest.mark.parametrize("value", [True, "1", None, float("inf"), 10**400])
def test_invalid_numeric_time_preserves_engine(value):
    engine = Engine(Settings())
    frame = np.zeros((8, 8, 3), np.uint8)
    engine.process(frame, 0)
    before = engine.stats()
    with pytest.raises(ValueError):
        engine.process(frame, value)
    assert engine.stats() == before and engine.last_time == 0
    engine.process(frame, .1)


@pytest.mark.parametrize("shape", [(10, 10, 3), (64, 128, 3), (32, 99, 3)])
@pytest.mark.parametrize("strided", [False, True])
def test_identity_resize_elision_preserves_jpeg_motion_and_input(shape, strided):
    rng = np.random.default_rng(42)
    old = Engine(Settings(width=128, height=64, compensate_illumination=True))
    new = Engine(old.cfg)
    resize = cv2.resize
    for i in range(8):
        if strided:
            frame = rng.integers(0, 256, (shape[0], shape[1] * 2, 3),
                                 dtype=np.uint8)[:, ::2, :]
        else:
            frame = rng.integers(0, 256, shape, dtype=np.uint8)
        before = frame.copy()
        # Emulate previous identity-copy preprocessing independently.
        expected = old.process(resize(frame, (shape[1], shape[0]),
                                      interpolation=cv2.INTER_AREA), i * .2)
        with patch("sanvic.engine.cv2.resize", side_effect=AssertionError("identity resize")):
            actual = new.process(frame, i * .2)
        assert actual == expected
        assert np.array_equal(frame, before)
        assert np.array_equal(new.previous, old.previous)
        assert tuple(new.buffer._items) == tuple(old.buffer._items)
        assert new.stats() == old.stats()


@pytest.mark.parametrize("layout", ["normal", "reversed", "fortran"])
def test_compensation_exact_against_sorted_lower_median(layout):
    rng = np.random.default_rng(41)
    for h, w in [(1, 1), (2, 2), (31, 32), (33, 63), (320, 320)]:
        previous = rng.integers(0, 256, (h, w), dtype=np.uint8)
        gray = rng.integers(0, 256, (h, w), dtype=np.uint8)
        if layout == "reversed":
            previous, gray = previous[:, ::-1], gray[:, ::-1]
        elif layout == "fortran":
            previous, gray = np.asfortranarray(previous), np.asfortranarray(gray)
        before, after = previous.copy(), gray.copy()
        sy, sx = (h + 31) // 32, (w + 31) // 32
        delta = gray.astype(np.int16) - previous.astype(np.int16)
        sample = sorted(delta[::sy, ::sx].ravel().tolist())
        offset = sample[(len(sample) - 1) // 2]
        motion = np.count_nonzero(np.abs(delta - offset) > 24) / gray.size
        assert _compensated_motion(gray, previous) == (motion, offset)
        np.testing.assert_array_equal(gray, after)
        np.testing.assert_array_equal(previous, before)
