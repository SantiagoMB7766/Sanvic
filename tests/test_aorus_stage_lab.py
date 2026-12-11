import pytest

from tools import aorus_stage_lab as lab


def test_generated_stages_account_for_each_frame_and_close():
    result = lab.run(3, None, 1)
    stages = result["stages"]
    assert result["frames"] == 3 and result["frames_omitted"] == 0
    assert result["inferences"] == 0 and result["inferences_omitted"] == 3
    assert result["source_closed"]
    assert stages["prepare"]["calls"] == stages["close"]["calls"] == 1
    assert stages["model_load"]["calls"] == stages["inference"]["calls"] == 0
    for name in ("capture_decode", "contours", "presentation"):
        assert stages[name]["calls"] == 3
        assert stages[name]["wall_ns"]["p50"] is not None
        assert stages[name]["wall_ns"]["p95"] is None
    for clock in ("wall", "cpu"):
        total = sum(stage[f"{clock}_ns"]["total"] for stage in stages.values())
        assert result[f"{clock}_ns"] == total + result[f"{clock}_unattributed_ns"]
    assert not result["physical_budget_validated"]


def test_inference_is_separate_and_source_closes_on_error(monkeypatch, tmp_path):
    seen = []

    class Detector:
        def detect(self, frame):
            assert frame.shape == (240, 320, 3)
            return [object()]

    def capture(source):
        seen.append(source)
        if len(seen) == 3:
            raise RuntimeError("decode failure")
        return original_capture(source)

    original_capture = lab._capture
    monkeypatch.setattr(lab, "YoloXDetector", lambda *args: Detector())
    monkeypatch.setattr(lab, "_capture", capture)
    result = lab.run(2, tmp_path / "weights.onnx", 1)
    assert result["detector_proposals"] == result["inferences"] == 2
    assert result["stages"]["model_load"]["calls"] == 1
    with pytest.raises(RuntimeError, match="decode failure"):
        lab.run(1, None, 1)
    assert seen[-1].closed


def test_nearest_rank_percentiles_require_tail_support():
    result = lab._distribution(list(range(1, 101)))
    assert (result["p50"], result["p95"], result["p99"]) == (50, 95, 99)
    assert lab._distribution(list(range(99)))["p99"] is None
    assert lab._distribution([])["max"] is None
