import numpy as np

from tools.virtual_tracking import TemporalBackgroundMask


def _reference():
    return np.random.default_rng(42).integers(35, 86, (128, 160, 3), dtype=np.uint8)


def _frame(background, x=90, distractor=None):
    image = background.copy()
    mask = np.zeros((128, 160), np.uint8)
    if x is not None:
        image[49:91, x:x+5] = (180, 50, 175)
        mask[49:91, x:x+5] = 255
    if distractor is not None:
        y, left = distractor
        image[y:y+5, left:left+5] = (190, 185, 175)
    return image, mask


def test_selects_observed_component_and_preserves_extrema():
    reference = _reference()
    provider = TemporalBackgroundMask(reference)
    for i in range(10):
        frame, expected = _frame(reference, 90+i, (20, 30) if i == 5 else None)
        status, mask = provider(frame)
        assert status == "ok"
        assert np.array_equal(mask, expected)
    assert provider.reference_bytes == 122880


def test_rejects_competing_nearby_component_and_never_reseeds():
    reference = _reference()
    provider = TemporalBackgroundMask(reference)
    assert provider(_frame(reference)[0])[0] == "ok"
    image, _ = _frame(reference, 91, (67, 100))
    assert provider(image) == ("association", None)
    assert provider(_frame(reference)[0]) == ("association_lost", None)


def test_loss_and_first_frame_ambiguity():
    reference = _reference()
    provider = TemporalBackgroundMask(reference)
    assert provider(_frame(reference, distractor=(20, 30))[0]) == ("association", None)
    assert provider(_frame(reference)[0]) == ("association_lost", None)
    provider = TemporalBackgroundMask(reference)
    assert provider(_frame(reference)[0])[0] == "ok"
    assert provider(_frame(reference, None, (20, 30))[0]) == ("association", None)
    assert provider(_frame(reference)[0]) == ("association_lost", None)


def test_registration_and_geometry_rejections():
    reference = _reference()
    provider = TemporalBackgroundMask(reference)
    assert provider(_frame(reference)[0])[0] == "ok"
    image, _ = _frame(reference, 91)
    image[95, 10] = (255, 255, 255)
    assert provider(image) == ("registration", None)
    assert provider(_frame(reference)[0]) == ("association_lost", None)
    provider = TemporalBackgroundMask(reference)
    assert provider(_frame(reference)[0])[0] == "ok"
    image, _ = _frame(reference, 91)
    image[49:91, 96:100] = (180, 50, 175)
    assert provider(image) == ("geometry", None)


def test_requires_flow_agreement_for_distractor(monkeypatch):
    from sanvic.offline_flow_consistency import FlowStep
    from tools import virtual_tracking

    reference = _reference()
    provider = TemporalBackgroundMask(reference)
    assert provider(_frame(reference)[0])[0] == "ok"
    monkeypatch.setattr(virtual_tracking, "flow_step", lambda *a, **k: FlowStep(None, "cycle_mismatch"))
    assert provider(_frame(reference, 91, (20, 30))[0]) == ("association", None)


def test_shared_end_to_end_comparison():
    from tools.virtual_tracking import experiment

    report = experiment()
    for profile in ("plain", "texture", "light"):
        baseline, candidate = (report[profile][method] for method in ("background", "temporal"))
        for key in ("decided", "matched", "missed", "wrong", "extra"):
            assert candidate[key] == baseline[key]
        for old, new in zip(baseline["rows"], candidate["rows"], strict=True):
            assert old["status"] == new["status"]
            assert old["passages"] == new["passages"]
    distractor = report["distractor"]
    assert distractor["temporal"]["matched"] > distractor["background"]["matched"]
    assert distractor["temporal"]["missed"] < distractor["background"]["missed"]
    assert distractor["temporal"]["wrong"] == distractor["temporal"]["extra"] == 0
    assert all(row["status"] not in ("passage", "no_contact")
               for row in distractor["temporal"]["rows"] if row["scene"] == "occluded_translation")
