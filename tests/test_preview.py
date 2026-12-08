import gc
import weakref

import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.preview import PreviewCache, PreviewState, draw_overlay


BOX = Detection(0, "person", .87, (2., 3., 22., 28.))
SHAPE = (32, 32)


def test_skipped_frames_keep_last_boxes_but_empty_inference_clears_immediately():
    cache = PreviewCache()
    fresh = cache.observe((BOX,), SHAPE, 0, 100)
    assert fresh == PreviewState((BOX,), 0, False)
    held = cache.observe(None, SHAPE, .2, 100.3)
    assert held.detections == (BOX,) and held.held
    assert held.age_seconds == pytest.approx(.3)
    assert cache.observe((), SHAPE, .3, 100.4).detections == ()
    assert cache.observe(None, SHAPE, .4, 100.5).detections == ()


@pytest.mark.parametrize("time,wall", [(1.5, 100), (.2, 101.5), (10, 110)])
def test_source_and_wall_clocks_can_each_expire_without_refresh(time, wall):
    cache = PreviewCache()
    cache.observe((BOX,), SHAPE, 0, 100)
    assert cache.observe(None, SHAPE, time, wall) == PreviewState()


def test_expired_data_never_returns_without_another_inference():
    cache = PreviewCache(.5)
    cache.observe((BOX,), SHAPE, 0, 100)
    assert cache.observe(None, SHAPE, .5, 100.5).detections == ()
    assert cache.observe(None, SHAPE, 1, 101).detections == ()
    assert cache.observe((BOX,), SHAPE, 2, 102).detections == (BOX,)


def test_shape_change_invalidates_old_coordinates_but_accepts_new_inference():
    cache = PreviewCache()
    cache.observe((BOX,), SHAPE, 0, 100)
    assert cache.observe(None, (64, 64), .1, 100.1).detections == ()
    assert cache.observe((BOX,), (64, 64), .2, 100.2).detections == (BOX,)


def test_hold_zero_shows_only_fresh_inferences_even_at_duplicate_times():
    cache = PreviewCache(0)
    assert cache.observe((BOX,), SHAPE, 0, 100).detections == (BOX,)
    assert cache.observe(None, SHAPE, 0, 100).detections == ()


@pytest.mark.parametrize("value", [-1, 5.01, float('nan'), float('inf'), True, "1"])
def test_invalid_hold_is_rejected(value):
    with pytest.raises(ValueError):
        PreviewCache(value)


@pytest.mark.parametrize("value", [0, 301, True, 1.5])
def test_box_limit_is_explicit(value):
    with pytest.raises(ValueError):
        PreviewCache(max_boxes=value)


@pytest.mark.parametrize("args", [
    ((BOX,), SHAPE, -1, 100), ((BOX,), SHAPE, 0, float('nan')),
    ((BOX,), SHAPE, True, 100), ((BOX,), [32, 32], 0, 100),
    ((BOX,), (0, 32), 0, 100), ([BOX], SHAPE, 0, 100),
    ((BOX, BOX), SHAPE, 0, 100),
    ((Detection(0, 'x', float('nan'), BOX.box_xyxy),), SHAPE, 0, 100),
    ((Detection(0, 'x', .5, (0., 0., 33., 20.)),), SHAPE, 0, 100),
    ((Detection(0, 'x' * 65, .5, BOX.box_xyxy),), SHAPE, 0, 100),
    ((Detection(0, 'x', .5, (0., 0., float('inf'), 20.)),), SHAPE, 0, 100),
])
def test_invalid_update_leaves_previous_cache_untouched(args):
    cache = PreviewCache(max_boxes=1)
    cache.observe((BOX,), SHAPE, 0, 99)
    with pytest.raises(ValueError):
        cache.observe(*args)
    assert cache.observe(None, SHAPE, .1, 99.1).detections == (BOX,)


@pytest.mark.parametrize("timestamp,wall", [(.9, 101), (1.1, 99.9)])
def test_backwards_clock_is_rejected_without_state_change(timestamp, wall):
    cache = PreviewCache()
    cache.observe((BOX,), SHAPE, 1, 100)
    with pytest.raises(ValueError):
        cache.observe(None, SHAPE, timestamp, wall)
    assert cache.observe(None, SHAPE, 1.2, 100.2).detections == (BOX,)


def test_old_inferences_are_released_instead_of_accumulated():
    cache = PreviewCache()
    class ObservableDetection(Detection):
        pass

    refs = []
    for i in range(1000):
        d = ObservableDetection(0, "person", .87, BOX.box_xyxy)
        refs.append(weakref.ref(d))
        cache.observe((d,), SHAPE, i / 25, i / 25)
    del d
    gc.collect()
    assert sum(r() is not None for r in refs) == 1
    cache.observe(None, SHAPE, 100, 100)
    gc.collect()
    assert not any(r() is not None for r in refs)


def test_renderer_uses_the_supplied_copy_and_does_not_mutate_source_or_scores():
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    view = frame.copy()
    state = PreviewState((BOX,), .3, True)
    draw_overlay(view, state)
    assert np.count_nonzero(view) > 0
    assert not frame.any()
    assert state.detections == (BOX,) and state.age_seconds == .3


def test_explicit_capture_gap_clears_boxes_even_before_ttl():
    cache = PreviewCache()
    cache.observe((BOX,), SHAPE, 0, 100)
    assert cache.observe(None, SHAPE, .2, 100.2, reset=True) == PreviewState()
    assert cache.observe((BOX,), SHAPE, .3, 100.3, reset=True).detections == (BOX,)



@pytest.mark.parametrize("enabled,held,expected", [(False, False, 0), (True, True, 0), (True, False, 4)])
def test_contours_are_opt_in_fresh_and_capped(monkeypatch, enabled, held, expected):
    calls = []
    view = np.zeros((240, 320, 3), dtype=np.uint8)

    def approximate(image, box):
        assert not image.any()
        calls.append(box)
        return np.array([[[3, 4]], [[20, 4]], [[12, 24]]], dtype=np.int32)

    monkeypatch.setattr("sanvic.preview.approximate_contour", approximate)
    draw_overlay(view, PreviewState((BOX,) * 6, 0., held), contours=enabled)
    assert len(calls) == expected
    assert view.any()
