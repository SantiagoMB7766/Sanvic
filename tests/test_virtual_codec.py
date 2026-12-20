from fractions import Fraction as Q

import cv2
import numpy as np
import pytest

from tools.virtual_background import _inputs
from tools.virtual_codec import CodecForegroundMask, _measure, experiment, transport
from tools.virtual_tracking import TemporalBackgroundMask
from sanvic.offline_virtual_lab import Scene


def _fixture():
    scene = Scene("translation", "scale_pair", vx=Q(4, 5))
    return _inputs(scene, 10, "texture", 42)


def test_registration_and_format():
    reference, frames = _fixture()
    provider = CodecForegroundMask(reference)
    assert provider(frames[0][1])[0] == "ok"
    assert provider(np.zeros((10, 10), np.uint8)) == ("format", None)
    with pytest.raises(ValueError):
        CodecForegroundMask(np.zeros((128, 160), np.uint8))
    assert CodecForegroundMask(np.zeros_like(reference))(reference) == ("registration", None)
    for dx in (-2, 2):
        moved = cv2.warpAffine(reference, np.float32([[1, 0, dx], [0, 1, 0]]),
                               (160, 128), borderMode=cv2.BORDER_REPLICATE)
        assert provider(moved) == ("registration", None)
    assert provider.reference_bytes == 102640


@pytest.mark.parametrize("codec", ("FFV1", "MJPG", "mp4v", "VP80"))
def test_codec_admits_object_rejects_shift(codec):
    reference, frames = _fixture()
    try:
        empty, = transport([reference], codec, 10)
        decoded = transport([f for _, f in frames], codec, 10)
    except RuntimeError as error:
        if codec != "FFV1" and "unavailable" in str(error):
            pytest.skip(str(error))
        raise
    provider = CodecForegroundMask(empty)
    for image in decoded:
        status, mask = provider(image)
        assert status == "ok"
        assert mask is not None and mask[:91].any() and not mask[91:].any()
    moved = cv2.warpAffine(reference, np.float32([[1, 0, 2], [0, 1, 0]]),
                           (160, 128), borderMode=cv2.BORDER_REPLICATE)
    shifted, = transport([moved], codec, 10)
    assert provider(shifted) == ("registration", None)


def test_temporal_loss_is_terminal():
    reference, frames = _fixture()
    provider = TemporalBackgroundMask(reference, mask_factory=CodecForegroundMask)
    assert provider(frames[0][1])[0] == "ok"
    assert provider(reference) == ("missing", None)
    assert provider(frames[1][1]) == ("association_lost", None)


def test_measure_counts_missing_and_boundary_errors():
    truth = np.zeros((128, 160), np.uint8)
    truth[49:91, 90:95] = 255
    assert _measure(None, truth)["iou"] == 0
    assert _measure(truth, truth)["exact"]
    assert _measure(truth, np.zeros_like(truth))["false_nonempty"]
    shifted = np.roll(truth, 2, axis=1)
    assert _measure(shifted, truth)["extrema_error_px"] == 2


def test_common_report_preserves_denominators():
    report = experiment()
    assert report["codec"] == "FFV1"
    for profile in report["profiles"].values():
        for method in profile.values():
            assert (method["clips"], method["frames"]) == (12, 114)
            assert method["exact"] <= method["observed"] <= 114
            assert 0 <= method["mean_object_iou"] <= 1
            assert sum(len(row["samples"]) for row in method["rows"]) == 114
