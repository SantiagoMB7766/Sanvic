from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from sanvic.detection import COCO_LABELS, Detection
from tools.visual_live import GAP, Pass, preview


def frame(x):
    image = np.zeros((160, 240, 3), np.uint8)
    image[58:102, x-22:x+22] = np.random.default_rng(42).integers(
        0, 256, (44, 44, 3), dtype=np.uint8)
    return image


@pytest.mark.parametrize('start,step,direction', [(60, 4, 'derecha'), (180, -4, 'izquierda')])
def test_visual_pass(start, step, direction):
    attempt = Pass((start-22, 58, start+22, 102), 120, 0)
    for i in range(30):
        points, result = attempt.step(frame(start+i*step), i*33_000_000)
        assert points is not None
        if result:
            break
    assert direction in result
    assert 20 <= i <= 23


def test_loss_or_gap_never_confirms():
    for delay in (GAP, GAP+1):
        attempt = Pass((38, 58, 82, 102), 120, 0)
        assert attempt.step(frame(60), 0)[1] is None
        points, result = attempt.step(np.zeros_like(frame(60)), delay)
        assert points is None and 'Paso visual' not in result


@pytest.mark.parametrize('case', ['ok', 'missing', 'outside', 'multiple'])
def test_detector_endpoints_only(case):
    def bottle(x):
        return Detection(COCO_LABELS.index('bottle'), 'bottle', .9, (x-32, 10, x+32, 150))

    detector = Mock()
    first, last = bottle(60), bottle(148)
    endings = {'ok': (last,), 'missing': (), 'outside': (first,), 'multiple': (first, last)}
    detector.detect.side_effect = [(first,), endings[case]]
    attempt = Pass((38, 58, 82, 102), 120, 0, detector)
    for i in range(30):
        image = frame(60 + i*4)
        _, result = attempt.step(image, i*33_000_000)
        if result:
            break
        image.fill(255)  # Overlay must not contaminate the detector input.
        detector.detect.assert_not_called()
    assert detector.detect.call_count == 2
    assert np.array_equal(detector.detect.call_args_list[0].args[0], frame(60))
    assert ('Paso visual' in result) == (case == 'ok')


def test_stationary_limit(monkeypatch):
    monkeypatch.setattr('tools.visual_live.LIMIT', 3)
    attempt = Pass((38, 58, 82, 102), 120, 0)
    for i in range(3):
        _, result = attempt.step(frame(60), i*33_000_000)
    assert result == 'Sin paso confirmado'


@pytest.mark.parametrize('failure', [False, True])
def test_release_on_failure_or_exit(monkeypatch, failure):
    camera = Mock()
    camera.read.return_value = (not failure, frame(60))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'waitKey', Mock(return_value=ord('q')))
    if failure:
        with pytest.raises(RuntimeError):
            preview(camera)
    else:
        preview(camera)
    camera.release.assert_called_once()
    cv2.destroyAllWindows.assert_called_once()


def test_camera_loop_with_restart_and_crossing(monkeypatch):
    camera = Mock()
    images = [frame(60)] * 3 + [frame(60+4*i) for i in range(24)]
    camera.read.side_effect = [(True, im.copy()) for im in images]
    keys = [32, ord('r'), 32] + [-1]*23 + [ord('q')]
    monkeypatch.setattr('tools.visual_live.monotonic_ns',
                        Mock(side_effect=(i*16_000_000 for i in range(100))))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'putText'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    monkeypatch.setattr(cv2, 'waitKey', Mock(side_effect=keys))
    preview(camera)
    assert any('Paso visual hacia la derecha' in c.args[1] for c in cv2.putText.call_args_list)
    camera.release.assert_called_once()
