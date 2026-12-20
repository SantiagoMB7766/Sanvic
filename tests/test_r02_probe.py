import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from sanvic.detection import Detection
from tools import r02_probe, visual_live


def fake_model(monkeypatch, path, *, change=False, accept_bad=False):
    loads = []

    class Detector:
        def __init__(self, candidate):
            loads.append(candidate)
            if candidate != path:
                assert candidate.stat().st_size == r02_probe.MODEL_SIZE_BYTES
                if not accept_bad:
                    raise ValueError('bad export')

        def detect(self, frame):
            if not frame.any():
                return ()
            score = .8 if change and len(loads) > 1 else .9
            return (Detection(11, 'stop sign', score, (1., 1., 200., 200.)),)

    monkeypatch.setattr(visual_live, 'YoloXDetector', Detector)
    return loads


def test_rehearsal_preserves_original_and_cleans_candidate(monkeypatch, tmp_path):
    model = tmp_path / 'approved.onnx'
    model.write_bytes(b'original')
    loads = fake_model(monkeypatch, model)
    result = r02_probe.exercise(model)
    assert result['restored'] and result['submission_blocked'] and result['same_detections']
    assert len(loads) == 3 and loads[0] == loads[2] == model
    assert not loads[1].exists()
    assert model.read_bytes() == b'original'


@pytest.mark.parametrize('bad', [True, False])
def test_probe_rejects_bad_transition_without_success_report(monkeypatch, tmp_path, capsys, bad):
    path = tmp_path / 'local.onnx'
    path.touch()
    loads = fake_model(monkeypatch, path, change=not bad, accept_bad=bad)
    monkeypatch.setattr('sys.argv', ['probe', '--model', str(path)])
    monkeypatch.setattr(r02_probe.cv2, 'setNumThreads', Mock())
    monkeypatch.setattr(r02_probe.cv2.ocl, 'setUseOpenCL', Mock())
    with pytest.raises(SystemExit) as exc:
        r02_probe.main()
    assert exc.value.code == 2 and not capsys.readouterr().out
    assert not loads[1].exists()


def test_supplied_yolox_drill():
    path = os.environ.get('SANVIC_TEST_MODEL')
    if not path:
        pytest.skip('Requires explicitly supplied local YOLOX-S')
    assert r02_probe.exercise(Path(path))['restored']
