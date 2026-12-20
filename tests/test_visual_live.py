from threading import Event
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from sanvic.detection import COCO_LABELS, Detection
from tools.visual_live import GAP, BottleChecks, Pass, main, preview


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
    checks = BottleChecks(detector)
    try:
        start = np.array([[38, 58], [81, 101]])
        checks.submit((frame(60), start), (frame(148), start + [88, 0]))
    finally:
        checks.close()
    assert detector.detect.call_count == 2
    assert (checks.status() == 'Botella en ambos extremos') == (case == 'ok')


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
    preview(camera, mirror=False)
    assert any('Paso visual hacia la derecha' in c.args[1] for c in cv2.putText.call_args_list)
    camera.release.assert_called_once()


def test_continuous_roundtrip_and_loss():
    attempt = Pass((38, 58, 82, 102), 120, 0)
    events = []
    xs = [*range(60, 181, 4), *([180]*4), *range(176, 59, -4)]
    for i, x in enumerate(xs):
        points, message = attempt.step(frame(x), i*33_000_000)
        assert points is not None
        assert points[:, 0].mean() == pytest.approx(x-.5, abs=1.)
        if message:
            events.append(message)
    assert attempt.count == len(events) == 2
    assert 'derecha' in events[0] and 'izquierda' in events[1]
    assert attempt.step(frame(60), len(xs)*33_000_000 + GAP)[0] is None


@pytest.mark.parametrize('reset', [True, False])
def test_slow_verification_has_no_backlog_or_stale_result(reset):
    release = Event()
    started = Event()

    def detect(image):
        started.set()
        assert release.wait(5)
        return ()

    detector = Mock(detect=Mock(side_effect=detect))
    checks = BottleChecks(detector)
    endpoint = (frame(60), np.array([[38, 58], [81, 101]]))
    try:
        checks.submit(endpoint, endpoint)
        assert started.wait(5)
        if reset:
            checks.reset()
        else:
            checks.submit(endpoint, endpoint)
        label = checks.status()
        assert label == ('YOLOX-S listo' if reset else 'YOLOX ocupado: paso sin verificar')
    finally:
        release.set()
        checks.close()
    assert checks.status() == label
    detector.detect.assert_called_once()


def test_mirror_default_and_switch(monkeypatch):
    camera = Mock()
    camera.read.side_effect = [(True, frame(60)), (True, frame(60))]
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'putText', 'line', 'rectangle'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    monkeypatch.setattr(cv2, 'waitKey', Mock(side_effect=[ord('m'), ord('q')]))
    preview(camera)
    a, b = cv2.imshow.call_args_list
    np.testing.assert_array_equal(a.args[1], frame(60)[:, ::-1])
    np.testing.assert_array_equal(b.args[1], frame(60))


def test_model_probe_does_not_open_camera(monkeypatch):
    factory = Mock()
    monkeypatch.setattr('tools.visual_live.YoloXDetector', factory)
    monkeypatch.setattr('sys.argv', ['live', '--model', 'test.onnx', '--check-model'])
    monkeypatch.setattr(cv2, 'VideoCapture', Mock())
    monkeypatch.setattr(cv2, 'setNumThreads', Mock())
    main()
    cv2.VideoCapture.assert_not_called()
    factory.return_value.detect.assert_called_once()


def test_camera_keeps_tracking_after_crossing_with_model(monkeypatch):
    camera = Mock()
    xs = [60, *range(60, 181, 4), *range(176, 59, -4)]
    camera.read.side_effect = [(True, frame(x)) for x in xs]
    detector = Mock()
    detector.detect.return_value = (Detection(
        COCO_LABELS.index('bottle'), 'bottle', .9, (1, 1, 239, 159)),)
    monkeypatch.setattr('tools.visual_live.monotonic_ns',
                        Mock(side_effect=(i*16_000_000 for i in range(200))))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'polylines', 'putText'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    keys = [32] + [-1]*(len(xs)-2) + [ord('q')]
    monkeypatch.setattr(cv2, 'waitKey', Mock(side_effect=keys))
    preview(camera, detector, mirror=False)
    assert cv2.polylines.call_count == len(xs)-1
    assert any('Pasos: 2' in c.args[1] for c in cv2.putText.call_args_list)
    assert detector.detect.call_count in (2, 4)
    np.testing.assert_array_equal(detector.detect.call_args_list[0].args[0], frame(60))
    assert np.count_nonzero(detector.detect.call_args_list[1].args[0]) == np.count_nonzero(frame(60))


def test_missing_model_reports_installer_before_capture(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr('sys.argv', ['live', '--model', str(tmp_path/'missing.onnx')])
    monkeypatch.setattr(cv2, 'VideoCapture', Mock())
    monkeypatch.setattr(cv2, 'setNumThreads', Mock())
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert 'Prepare-Webcam.cmd' in capsys.readouterr().err
    cv2.VideoCapture.assert_not_called()
