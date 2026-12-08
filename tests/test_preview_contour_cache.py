import gc
import weakref

import cv2
import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.preview import ContourCache, PreviewCache, PreviewState, draw_overlay

BOX = Detection(0, 'person', .87, (2., 3., 22., 28.))
SHAPE = (32, 32)
POLYGON = np.array([[[3, 4]], [[20, 4]], [[12, 24]]], dtype=np.int32)


@pytest.mark.parametrize('invalidate', ['empty', 'gap', 'shape', 'source_ttl', 'wall_ttl', 'unrelated'])
def test_contour_cache_clears_and_never_resurrects(monkeypatch, invalidate):
    cache, contour = PreviewCache(), ContourCache()
    frame = np.zeros((*SHAPE, 3), dtype=np.uint8)
    calls = []

    def approximate(image, box):
        calls.append(box)
        return POLYGON.copy()

    monkeypatch.setattr('sanvic.preview.approximate_contour', approximate)
    fresh = cache.observe((BOX,), SHAPE, 0, 100)
    initial = contour.resolve(frame, fresh)
    held = cache.observe(None, SHAPE, .2, 100.2)
    assert contour.resolve(frame, held) is initial
    assert len(calls) == 1
    if invalidate == 'empty':
        state = cache.observe((), SHAPE, .3, 100.3)
    elif invalidate == 'gap':
        state = cache.observe(None, SHAPE, .3, 100.3, reset=True)
    elif invalidate == 'shape':
        frame = np.zeros((64, 64, 3), dtype=np.uint8)
        state = cache.observe(None, (64, 64), .3, 100.3)
    elif invalidate == 'source_ttl':
        state = cache.observe(None, SHAPE, 1.5, 100.3)
    elif invalidate == 'wall_ttl':
        state = cache.observe(None, SHAPE, .3, 101.5)
    else:
        state = PreviewState(tuple([BOX]), .3, True)
    assert contour.resolve(frame, state) == ()
    assert contour.resolve(frame, held) == ()
    assert len(calls) == 1


def test_new_observation_recomputes_even_same_tuple_and_releases_old_geometry(monkeypatch):
    cache, contour = PreviewCache(), ContourCache()
    frame = np.zeros((*SHAPE, 3), dtype=np.uint8)
    calls = []

    def approximate(image, box):
        calls.append(box)
        return POLYGON.copy()

    monkeypatch.setattr('sanvic.preview.approximate_contour', approximate)
    detections = (BOX,) * 6
    initial = contour.resolve(frame, cache.observe(detections, SHAPE, 0, 100))
    refs = [weakref.ref(p) for p in initial]
    del initial
    assert len(calls) == 4
    contour.resolve(frame, cache.observe(detections, SHAPE, 1, 101))
    gc.collect()
    assert len(calls) == 8
    assert all(ref() is None for ref in refs)
    frame_ref = weakref.ref(frame)
    del frame
    gc.collect()
    assert frame_ref() is None


def test_render_held_contour_distinguishes_age_and_never_resegments(monkeypatch):
    cache, contour = PreviewCache(), ContourCache()
    calls, colors, labels = [], [], []

    def approximate(image, box):
        calls.append(box)
        return POLYGON.copy()

    monkeypatch.setattr('sanvic.preview.approximate_contour', approximate)
    monkeypatch.setattr(cv2, 'polylines', lambda image, pts, closed, color, thickness: colors.append(color))
    monkeypatch.setattr(cv2, 'putText', lambda image, text, *a: labels.append(text))
    frame = np.zeros((*SHAPE, 3), dtype=np.uint8)
    fresh = cache.observe((BOX,), SHAPE, 0, 100)
    draw_overlay(frame.copy(), fresh, contours=True, contour_cache=contour)
    held = cache.observe(None, SHAPE, .2, 100.2)
    draw_overlay(frame.copy(), held, contours=True, contour_cache=contour)
    assert len(calls) == 1
    assert colors == [(0, 200, 255), (160, 160, 160)]
    assert any('contorno aprox.' in label for label in labels)
    assert any('contorno previo' in label for label in labels)
    assert any('retenido' in label for label in labels)
    draw_overlay(frame.copy(), held, contours=False, contour_cache=contour)
    assert contour.resolve(frame, held) == ()
    assert len(calls) == 1


def test_fallback_is_cached_without_retry_until_fresh(monkeypatch):
    cache, contour = PreviewCache(), ContourCache()
    frame = np.zeros((*SHAPE, 3), dtype=np.uint8)
    calls = []

    def approximate(image, box):
        calls.append(box)
        return None

    monkeypatch.setattr('sanvic.preview.approximate_contour', approximate)
    assert contour.resolve(frame, cache.observe((BOX,), SHAPE, 0, 100)) == (None,)
    assert contour.resolve(frame, cache.observe(None, SHAPE, .2, 100.2)) == (None,)
    assert len(calls) == 1
    assert contour.resolve(frame, cache.observe((BOX,), SHAPE, .3, 100.3)) == (None,)
    assert len(calls) == 2


def test_fast_profile_bounds_work_and_keeps_boxes_for_remaining_objects(monkeypatch):
    cache = PreviewCache()
    contour = ContourCache(profile="fast")
    calls = []
    rectangles = []
    monkeypatch.setattr("sanvic.preview.approximate_contour",
                        lambda image, box, *, max_side: calls.append(max_side) or POLYGON.copy())
    monkeypatch.setattr(cv2, "rectangle", lambda image, p1, p2, color, thickness:
                        rectangles.append(thickness))
    frame = np.zeros((*SHAPE, 3), dtype=np.uint8)
    fresh = cache.observe((BOX,) * 6, SHAPE, 0, 100)
    draw_overlay(frame, fresh, contours=True, contour_cache=contour)
    assert calls == [64, 64]
    assert rectangles.count(2) == 4
    held = cache.observe(None, SHAPE, .2, 100.2)
    draw_overlay(frame, held, contours=True, contour_cache=contour)
    assert calls == [64, 64]
    assert contour.resolve(frame, cache.observe((), SHAPE, .3, 100.3)) == ()
    with pytest.raises(ValueError, match="profile"):
        ContourCache(profile="unknown")


@pytest.mark.parametrize("classes, expected", [
    ([1, 2, 0, 0, 0], [(2, 96), (3, 96)]),
    ([1, 2, 0], [(2, 96), (0, 64)]),
    ([1, 2, 3], [(0, 64), (1, 64)]),
    ([0], [(0, 96)]),
])
def test_balanced_prioritises_people_without_reordering_boxes(monkeypatch, classes, expected):
    frame = np.zeros((64, 64, 3), dtype=np.uint8)
    detections = tuple(Detection(c, "person" if c == 0 else "object", .9,
                                 (float(i + 1), 2., float(i + 21), 40.))
                       for i, c in enumerate(classes))
    calls = []

    def approximate(image, box, *, max_side):
        calls.append((int(box[0]) - 1, max_side))
        return POLYGON.copy()

    monkeypatch.setattr("sanvic.preview.approximate_contour", approximate)
    cache = ContourCache(profile="balanced")
    polygons = cache.resolve(frame, PreviewState(detections, 0., False))
    assert calls == expected
    assert {i for i, p in enumerate(polygons) if p is not None} == {i for i, _ in expected}
    assert cache.resolve(frame, PreviewState(detections, .1, True)) is polygons
    assert calls == expected
    assert cache.resolve(frame, PreviewState()) == ()


def test_balanced_does_not_invent_silhouette_when_segmentation_abstains(monkeypatch):
    frame = np.zeros((*SHAPE, 3), dtype=np.uint8)
    monkeypatch.setattr("sanvic.preview.approximate_contour", lambda *a, **k: None)
    cache = ContourCache(profile="balanced")
    assert cache.resolve(frame, PreviewState((BOX,), 0., False)) == (None,)
