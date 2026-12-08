import cv2
import numpy as np
import pytest
from sanvic.preview_contours import approximate_contour


def scene():
    frame = np.full((480, 640, 3), (25, 30, 35), np.uint8)
    cv2.ellipse(frame, (320, 240), (65, 110), 0, 0, 360, (180, 90, 230), -1)
    return frame, (220., 100., 420., 380.)


def test_fresh_shape():
    frame, box = scene()
    copy = frame.copy()
    contour = approximate_contour(frame, box)
    assert contour is not None
    assert 3 <= len(contour) <= 256
    assert contour.dtype == np.int32
    assert np.array_equal(frame, copy)
    x, y = contour[:, 0, :].T
    assert x.min() >= box[0] and x.max() < box[2]
    assert y.min() >= box[1] and y.max() < box[3]
    assert 0.5 * np.pi * 65 * 110 < cv2.contourArea(contour) < 1.5 * np.pi * 65 * 110


@pytest.mark.parametrize('box', [(0.,100.,420.,380.), (220.,100.,224.,380.), (220.,100.,641.,380.)])
def test_invalid_or_clipped_box_falls_back(box):
    frame, _ = scene()
    assert approximate_contour(frame, box) is None


def test_uniform_scene_falls_back():
    frame, box = scene()
    frame.fill(40)
    assert approximate_contour(frame, box) is None


def test_opencv_failure_falls_back(monkeypatch):
    frame, box = scene()
    def fail(*args):
        raise cv2.error('synthetic failure')
    monkeypatch.setattr(cv2, 'grabCut', fail)
    assert approximate_contour(frame, box) is None


def test_bounded_native_work(monkeypatch):
    frame, box = scene()
    grab = cv2.grabCut
    calls = []
    def check(image, mask, rect, bg, fg, iterations, mode):
        calls.append((image.shape, iterations))
        return grab(image, mask, rect, bg, fg, iterations, mode)
    monkeypatch.setattr(cv2, 'grabCut', check)
    approximate_contour(frame, box)
    assert len(calls) == 1 and max(calls[0][0][:2]) <= 96 and calls[0][1] == 1
