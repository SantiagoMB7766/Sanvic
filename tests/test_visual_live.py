from threading import Event
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from sanvic.detection import COCO_LABELS, Detection
from tools.visual_live import GAP, BottleChecks, Pass, main, preview


@pytest.fixture(autouse=True)
def mock_mouse(monkeypatch):
    monkeypatch.setattr(cv2, 'setMouseCallback', Mock())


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
@pytest.mark.parametrize('valid_first', [True, False])
def test_slow_verification_has_no_backlog_or_stale_result(reset, valid_first):
    release = Event()
    started = Event()

    def detect(image):
        started.set()
        assert release.wait(5)
        return bottle if valid_first else ()

    bottle = (Detection(COCO_LABELS.index('bottle'), 'bottle', .9, (28, 10, 92, 150)),)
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
        release.set()
        assert not checks.pending.result(timeout=5)
        assert checks.status() == label
        detector.detect.assert_called_once()
        detector.detect.side_effect = [bottle, bottle]
        checks.submit(endpoint, endpoint)
        assert checks.pending.result(timeout=5)
        assert checks.status() == 'Botella en ambos extremos'
        assert detector.detect.call_count == 3
    finally:
        release.set()
        checks.close()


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
    factory.return_value.detect.side_effect = [(), (Mock(class_id=11),)]
    monkeypatch.setattr('tools.visual_live.YoloXDetector', factory)
    monkeypatch.setattr('sys.argv', ['live', '--model', 'test.onnx', '--check-model'])
    monkeypatch.setattr(cv2, 'VideoCapture', Mock())
    monkeypatch.setattr(cv2, 'setNumThreads', Mock())
    main()
    cv2.VideoCapture.assert_not_called()
    assert factory.return_value.detect.call_count == 2


def _assert_first_pair(detector, images, direction):
    # The mock clock advances twice per frame. The first read precedes SPACE.
    label = next(c.args[1] for c in cv2.putText.call_args_list
                 if c.args[1].startswith(f'Paso visual hacia la {direction} ['))
    times = label.split('[')[1].split(']')[0].split(', ')
    start, end = [1 + round(float(t)/.032) for t in times]
    assert 1 < start < end
    for call, i in zip(detector.detect.call_args_list[:2], (start, end), strict=True):
        np.testing.assert_array_equal(call.args[0], images[i])
    return start, end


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
    start, end = _assert_first_pair(detector, [frame(x) for x in xs], 'derecha')
    assert xs[start] < 120 < xs[end]


def test_missing_model_reports_installer_before_capture(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr('sys.argv', ['live', '--model', str(tmp_path/'missing.onnx')])
    monkeypatch.setattr(cv2, 'VideoCapture', Mock())
    monkeypatch.setattr(cv2, 'setNumThreads', Mock())
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert 'Prepare-Webcam.cmd' in capsys.readouterr().err
    cv2.VideoCapture.assert_not_called()


def test_recover_after_occlusion_without_phantom_crossing():
    attempt = Pass((38, 58, 82, 102), 120, 0)
    blank = np.zeros_like(frame(60))
    for i, image in enumerate([frame(60), blank, blank, frame(180), frame(180), frame(180)]):
        points, message = attempt.step(image, i*33_000_000)
        if 1 <= i < 5:
            assert attempt.searching and points is None
    assert points is not None and 'nuevo tramo' in message
    assert attempt.count == 0 and len(attempt.samples) == 1
    for j in range(1, 31):
        points, _ = attempt.step(frame(180-4*j), (j+5)*33_000_000)
        assert points is not None
    assert attempt.count == 1 and 'izquierda' in attempt.last


def test_recovery_rejects_duplicate_wrong_and_expired_templates():
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    blank = np.zeros_like(frame(60))
    wrong = 255-frame(60)
    both = frame(60) + frame(180)
    for i, image in enumerate([blank, wrong, both, both, both], start=1):
        assert attempt.step(image, i*33_000_000)[0] is None
        assert attempt.searching and not attempt.samples
    points, message = attempt.step(frame(60), 5_000_000_001)
    assert points is None and not attempt.searching and 'ESPACIO' in message
    assert attempt.count == 0


def test_gap_and_reappearance_on_line_require_fresh_side():
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    for i in range(5):
        points, _ = attempt.step(frame(120), GAP+1+i*33_000_000)
        assert points is None and attempt.searching
    for i in range(1, 13):
        attempt.step(frame(120+4*i), GAP+1+(4+i)*33_000_000)
    assert not attempt.searching and attempt.count == 0


def test_camera_check_never_pairs_across_occlusion(monkeypatch):
    camera = Mock()
    images = [frame(60), frame(60), np.zeros_like(frame(60))]
    images += [frame(180)]*3 + [frame(x) for x in range(176, 59, -4)]
    camera.read.side_effect = [(True, im.copy()) for im in images]
    detector = Mock()
    detector.detect.return_value = (Detection(
        COCO_LABELS.index('bottle'), 'bottle', .9, (1, 1, 239, 159)),)
    monkeypatch.setattr('tools.visual_live.monotonic_ns',
                        Mock(side_effect=(i*16_000_000 for i in range(100))))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'putText'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    keys = [32] + [-1]*(len(images)-2) + [ord('q')]
    monkeypatch.setattr(cv2, 'waitKey', Mock(side_effect=keys))
    preview(camera, detector, mirror=False)
    assert detector.detect.call_count == 2
    start, end = _assert_first_pair(detector, images, 'izquierda')
    assert start > 5  # after loss and all three recovery frames
    assert np.any(images[start][:, 120:]) and np.any(images[end][:, :120])
    assert any('nuevo tramo' in c.args[1] for c in cv2.putText.call_args_list)


def test_recovery_keeps_prior_count_and_restarts_confirmation():
    attempt = Pass((38, 58, 82, 102), 120, 0)
    for i in range(31):
        attempt.step(frame(60+4*i), i*33_000_000)
    assert attempt.count == 1
    blank = np.zeros_like(frame(60))
    for j, im in enumerate([blank, frame(60), frame(60), blank, frame(60), frame(60)], 31):
        assert attempt.step(im, j*33_000_000)[0] is None
        assert attempt.count == 1
    assert attempt.step(frame(60), 37*33_000_000)[0] is not None
    assert len(attempt.samples) == 1 and attempt.count == 1


def test_retire_during_forward_blocks_second_call_and_late_publication(monkeypatch, tmp_path):
    started, release = Event(), Event()
    detector = Mock()

    def blocked(image):
        started.set()
        assert release.wait(5)
        return (Detection(COCO_LABELS.index('bottle'), 'bottle', .9, (1, 1, 239, 159)),)

    detector.detect.side_effect = blocked
    checks = BottleChecks(detector, tmp_path/'candidate.onnx')
    endpoint = (frame(60), np.array([[38, 58], [81, 101]]))
    factory = Mock()
    factory.return_value.detect.side_effect = [(), (Mock(class_id=11),)]
    monkeypatch.setattr('tools.visual_live.YoloXDetector', factory)
    try:
        checks.submit(endpoint, endpoint)
        assert started.wait(5)
        checks.retire()
        checks.submit(endpoint, endpoint)
        assert not checks.reload()
        factory.assert_not_called()
        assert 'solo etiqueta' in checks.status()
        release.set()
        checks.pending.result(timeout=5)
        assert checks.status() == 'Solo etiqueta'
        detector.detect.assert_called_once()
        assert checks.reload()
        assert factory.return_value.detect.call_count == 2
        assert checks.status() == 'YOLOX-S listo'
    finally:
        release.set()
        checks.close()


def test_failed_reload_does_not_restore_retired_model(tmp_path):
    path = tmp_path/'corrupt.onnx'
    path.write_bytes(b'bad')
    checks = BottleChecks(Mock(), path)
    try:
        checks.retire()
        assert not checks.reload()
        assert checks.detector is None and checks.retired.is_set()
        assert 'rechazado' in checks.status()
    finally:
        checks.close()


def test_live_retirement_preserves_visual_crossing(monkeypatch):
    camera = Mock()
    xs = [60, *range(60, 181, 4)]
    camera.read.side_effect = [(True, frame(x)) for x in xs]
    detector = Mock()
    monkeypatch.setattr('tools.visual_live.monotonic_ns',
                        Mock(side_effect=(i*16_000_000 for i in range(100))))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'putText'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    keys = [32] + [-1]*(len(xs)-2) + [ord('q')]
    keys[10] = ord('d')
    monkeypatch.setattr(cv2, 'waitKey', Mock(side_effect=keys))
    preview(camera, detector, mirror=False)
    detector.detect.assert_not_called()
    assert any('Pasos: 1 | Solo etiqueta' in c.args[1] for c in cv2.putText.call_args_list)


def test_real_yolox_release_and_restore_if_available():
    import gc
    import os
    from pathlib import Path
    import weakref

    from sanvic.detection import YoloXDetector

    supplied = os.environ.get('SANVIC_TEST_MODEL')
    if not supplied:
        pytest.skip('Requires explicitly supplied local YOLOX-S')
    path = Path(supplied)
    checks = BottleChecks(YoloXDetector(path), path)
    try:
        image = frame(60)
        before = checks.detector.detect(image)
        original = weakref.ref(checks.detector)
        checks.retire()
        gc.collect()
        assert original() is None
        assert checks.reload()
        assert checks.detector.detect(image) == before
    finally:
        checks.close()


@pytest.mark.parametrize('mirror', [False, True])
def test_mouse_selects_visible_patch_without_space(monkeypatch, mirror):
    camera = Mock()
    xs = [174, *range(174, 53, -4)]
    camera.read.side_effect = [(True, frame(x)) for x in xs]
    monkeypatch.setattr('tools.visual_live.monotonic_ns',
                        Mock(side_effect=(i*16_000_000 for i in range(100))))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'putText'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    steps = iter(range(len(xs)))

    def key(delay):
        i = next(steps)
        callback = cv2.setMouseCallback.call_args.args[1]
        if i == 0:
            callback(cv2.EVENT_LBUTTONDOWN, 66 if mirror else 174, 80, 0, None)
        if i == 10:
            callback(cv2.EVENT_LBUTTONDOWN, 120, 80, 0, None)
        return ord('q') if i == len(xs)-1 else -1

    monkeypatch.setattr(cv2, 'waitKey', key)
    preview(camera, mirror=mirror)
    direction = 'derecha' if mirror else 'izquierda'
    assert any('Paso visual hacia la '+direction in c.args[1] for c in cv2.putText.call_args_list)
    assert any('Pasos: 1' in c.args[1] for c in cv2.putText.call_args_list)


@pytest.mark.parametrize('results', [[(Mock(class_id=11),)], [(), ()], [(), (Mock(class_id=2),)]])
def test_reload_requires_negative_and_positive_controls(monkeypatch, results):
    factory = Mock()
    factory.return_value.detect.side_effect = results
    monkeypatch.setattr('tools.visual_live.YoloXDetector', factory)
    checks = BottleChecks(Mock(), 'model.onnx')
    try:
        checks.retire()
        assert not checks.reload()
        assert checks.detector is None and checks.retired.is_set()
    finally:
        checks.close()


def resized_label(x, side):
    image = np.zeros_like(frame(60))
    left, top = x - side//2, 80 - side//2
    image[top:top+side, left:left+side] = cv2.resize(frame(60)[58:102, 38:82], (side, side))
    return image


@pytest.mark.parametrize('side', [31, 37, 44, 51, 57])
def test_recover_resized_label_then_count_only_visible_pass(side):
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    assert attempt.step(np.zeros_like(frame(60)), 33_000_000)[0] is None
    for i in range(2, 5):
        points, message = attempt.step(resized_label(180, side), i*33_000_000)
        if i < 4:
            assert points is None
    assert points is not None and 'nuevo tramo' in message
    assert np.ptp(points[:, 0]) == pytest.approx(side-1, abs=.2)
    assert len(attempt.samples) == 1 and attempt.count == 0
    for i, x in enumerate(range(176, 59, -4), 5):
        attempt.step(resized_label(x, side), i*33_000_000)
    assert attempt.count == 1 and 'izquierda' in attempt.last


@pytest.mark.parametrize('left,right', [(31, 44), (44, 57), (57, 31)])
def test_resized_lookalike_vetoes_recovery_until_unique(left, right):
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    attempt.step(np.zeros_like(frame(60)), 33_000_000)
    pair = resized_label(60, left) + resized_label(180, right)
    for i in range(2, 6):
        assert attempt.step(pair, i*33_000_000)[0] is None
        assert attempt.searching and not attempt.samples and not attempt.streak
    for i in range(6, 9):
        points, _ = attempt.step(resized_label(180, right), i*33_000_000)
        assert (points is not None) == (i == 8)
    assert attempt.count == 0


@pytest.mark.parametrize('delay', [1, 2])
def test_new_competitor_during_confirmation_restarts_search(delay):
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    attempt.step(np.zeros_like(frame(60)), 33_000_000)
    single = resized_label(180, 57)
    for i in range(2, 2+delay):
        assert attempt.step(single, i*33_000_000)[0] is None
    pair = single + resized_label(60, 31)
    assert attempt.step(pair, (2+delay)*33_000_000)[0] is None
    assert attempt.streak == 0 and not attempt.samples
    for i in range(3):
        points, _ = attempt.step(single, (3+delay+i)*33_000_000)
        assert (points is not None) == (i == 2)
    assert attempt.count == 0


def test_webcam_scales_stay_local_and_close_releases_the_bank():
    from sanvic.offline_bottle_tracking import BottleTracker
    from sanvic.temporal import ObservationRef

    seed = (38, 58, 82, 102)
    preview_tracker = Pass(seed, 120, 0).tracker
    archive = BottleTracker('preview', seed)
    gray = cv2.cvtColor(frame(60), cv2.COLOR_BGR2GRAY)
    for tracker, sizes in [(archive, [37, 44, 51]), (preview_tracker, [31, 37, 44, 51, 57])]:
        tracker.update(ObservationRef('preview', 0, 0), gray)
        assert sorted(t.shape[0] for t in tracker._templates) == sizes
        tracker.close()
        assert not tracker._templates


@pytest.mark.parametrize('side', sorted(set(range(31, 58)) - {31, 37, 44, 51, 57}))
def test_intermediate_sizes_use_native_coordinates_and_scores(side):
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    attempt.step(np.zeros_like(frame(60)), 33_000_000)
    for i in range(3):
        points, _ = attempt.step(resized_label(179+i, side), (2+i)*33_000_000)
        assert (points is not None) == (i == 2)
    assert points[:, 0].min() == pytest.approx(181-side//2, abs=.2)
    assert np.ptp(points[:, 0]) == pytest.approx(side-1, abs=.2)
    assert attempt.count == 0
    attempt.tracker.close()
    assert not attempt.tracker._intermediate


@pytest.mark.parametrize('left,right', [(32, 32), (44, 39), (46, 44), (54, 35), (56, 56)])
def test_competing_intermediate_scales_do_not_confirm(left, right):
    attempt = Pass((38, 58, 82, 102), 120, 0)
    attempt.step(frame(60), 0)
    attempt.step(np.zeros_like(frame(60)), 33_000_000)
    pair = resized_label(60, left) + resized_label(180, right)
    for i in range(2, 6):
        assert attempt.step(pair, i*33_000_000)[0] is None
        assert attempt.streak == 0 and not attempt.samples


def _wide_frame(side, duplicate=False, *, height=360):
    image = np.zeros((height, 640, 3), np.uint8)
    top = (height-160)//2
    image[top:top+160, 400:] = resized_label(120, side)
    if duplicate:
        image[top:top+160, :240] = frame(60)
    return image


@pytest.mark.parametrize('height', [360, 480])
def test_parallel_preview_matches_serial_scores_and_reuses_workers(height):
    from sanvic.offline_bottle_tracking import _peak

    center = height//2
    attempt = Pass((498, center-22, 542, center+22), 320, 0)
    tracker = attempt.tracker
    try:
        seed = _wide_frame(44, height=height)
        assert attempt.step(seed, 0)[0] is not None
        assert tracker._workers is None
        for i, image in enumerate([_wide_frame(32, True, height=height),
                                   _wide_frame(39, height=height),
                                   _wide_frame(57, height=height)]):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            original = gray.copy()
            expected = _peak(gray, tracker._templates, local_maps=tracker._local_maps(gray))
            observed = tracker._recover(gray)
            np.testing.assert_array_equal(observed[0], expected[0])
            assert observed[1:] == expected[1:]
            np.testing.assert_array_equal(gray, original)
            if i == 0:
                pool = tracker._workers
                assert pool is not None and observed[2] < tracker._profile.min_separation
            assert tracker._workers is pool
    finally:
        tracker.close()
        tracker.close()
    assert tracker._workers is None and not tracker._templates
    with pytest.raises(RuntimeError):
        pool.submit(lambda: None)


@pytest.mark.parametrize('height,fault', [(360, 'submit'), (360, 'worker'), (360, 'local'),
                                          (480, 'submit'), (480, 'worker'), (480, 'local'),
                                          (480, 'local_worker')])
def test_parallel_preview_drains_failed_confirmation(monkeypatch, height, fault):
    from concurrent.futures import ThreadPoolExecutor
    from threading import current_thread

    center = height//2
    attempt = Pass((498, center-22, 542, center+22), 320, 0)
    tracker = attempt.tracker
    image = _wide_frame(44, height=height)
    attempt.step(image, 0)
    attempt.step(np.zeros_like(image), 33_000_000)
    assert attempt.step(image, 66_000_000)[0] is None
    pool = tracker._workers
    seen = set()
    original = cv2.matchTemplate
    submit = ThreadPoolExecutor.submit
    calls = []

    def match(gray, template, method):
        if current_thread() is not owner:
            seen.add(current_thread())
            if fault == 'worker':
                raise RuntimeError('worker')
            if fault == 'local_worker' and gray.shape != image.shape[:2]:
                raise RuntimeError('local_worker')
        return original(gray, template, method)

    def push(*args):
        if calls and fault == 'submit':
            raise RuntimeError('submit')
        calls.append(True)
        return submit(*args)

    owner = current_thread()
    monkeypatch.setattr(cv2, 'matchTemplate', match)
    monkeypatch.setattr(ThreadPoolExecutor, 'submit', push)
    if fault == 'local':
        monkeypatch.setattr(tracker, '_local_maps', Mock(side_effect=RuntimeError('local')))
    try:
        with pytest.raises(RuntimeError, match=fault):
            attempt.step(image, 99_000_000)
        assert seen and all(not worker.is_alive() for worker in seen)
        assert pool is not None and tracker._workers is None
        assert not tracker._templates and not tracker._intermediate
        assert attempt.count == 0
    finally:
        tracker.close()


def test_detector_frames_match_displayed_brackets_after_pause_and_return(monkeypatch):
    camera = Mock()
    xs = [60]*80 + list(range(64, 181, 4)) + [180]*8 + list(range(176, 59, -4))
    images = [frame(x) for x in xs]
    for i, image in enumerate(images):
        image[0, 0] = i
    camera.read.side_effect = [(True, frame(60))] + [(True, im.copy()) for im in images]
    monkeypatch.setattr('tools.visual_live.monotonic_ns',
                        Mock(side_effect=(i*20_000_000 for i in range(500))))
    for name in ('namedWindow', 'imshow', 'destroyAllWindows', 'putText'):
        monkeypatch.setattr(cv2, name, Mock())
    monkeypatch.setattr(cv2, 'getWindowProperty', Mock(return_value=1))
    monkeypatch.setattr(cv2, 'waitKey', Mock(side_effect=[32] + [-1]*(len(xs)-1) + [ord('q')]))
    checks = BottleChecks(Mock())
    monkeypatch.setattr(checks, 'submit', Mock())
    preview(camera, checks, mirror=False)
    assert checks.submit.call_count == 2
    labels = [call.args[1] for call in cv2.putText.call_args_list]
    for call, direction in zip(checks.submit.call_args_list, ('derecha', 'izquierda')):
        (start, p), (end, q) = call.args
        i, j = int(start[0, 0, 0]), int(end[0, 0, 0])
        assert i >= 80 and i < j
        assert f'Paso visual hacia la {direction} [{i*.04:.2f}, {j*.04:.2f}] s' in labels
        np.testing.assert_array_equal(start, images[i])
        np.testing.assert_array_equal(end, images[j])
        assert p[:, 0].mean() == pytest.approx(xs[i]-.5, abs=1.)
        assert q[:, 0].mean() == pytest.approx(xs[j]-.5, abs=1.)


@pytest.mark.parametrize('shape', [(160, 240), (360, 640)])
def test_uniform_loss_skips_search_until_texture_returns(monkeypatch, shape):
    image = np.zeros((*shape, 3), np.uint8)
    image[:160, :240] = frame(60)
    attempt = Pass((38, 58, 82, 102), shape[1]//2, 0)
    try:
        attempt.step(image, 0)
        with monkeypatch.context() as patch:
            patch.setattr(cv2, 'matchTemplate', Mock(side_effect=AssertionError('uniform')))
            for i, gray in enumerate((0, 97, 255), 1):
                assert attempt.step(np.full_like(image, gray), i*33_000_000)[0] is None
                assert attempt.tracker._workers is None
                assert not attempt.samples and not attempt.streak
        for i in (4, 5, 6):
            points, _ = attempt.step(image, i*33_000_000)
            assert (points is not None) == (i == 6)
        assert not attempt.count
    finally:
        attempt.tracker.close()


@pytest.mark.parametrize('texture', ['random', 'repeated', 'flat'])
def test_preview_features_match_full_frame_at_edges_and_half_pixels(texture, monkeypatch):
    from sanvic.offline_bottle_tracking import BottleTracker

    tracker = Pass((38, 58, 82, 102), 120, 0).tracker
    gray = np.random.default_rng(8822).integers(0, 256, (160, 240), np.uint8)
    if texture == 'repeated':
        gray[:] = (np.indices(gray.shape) // 5).sum(axis=0) % 2 * 255
    if texture == 'flat':
        gray.fill(97)
    extract = Mock(wraps=cv2.goodFeaturesToTrack)
    monkeypatch.setattr(cv2, 'goodFeaturesToTrack', extract)
    try:
        for x, y in [(2, 2), (192, 112), (38.5, 58.5), (72.5, 81.5)]:
            polygon = np.array([[x, y], [x+43, y+6], [x+37, y+43], [x, y+36]])
            expected = BottleTracker._features(tracker, gray, polygon)
            actual = tracker._features(gray, polygon)
            band = extract.call_args.args[0]
            assert band.shape[0] <= 51 and band.shape[1] == gray.shape[1]
            assert np.shares_memory(gray, band)
            if texture == 'flat':
                assert actual is expected is None
            else:
                assert expected is not None and actual.dtype == expected.dtype
                np.testing.assert_array_equal(actual, expected)
    finally:
        tracker.close()
