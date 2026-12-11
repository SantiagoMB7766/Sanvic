import io
import json

import pytest

from tools.recognition_diagnosis import diagnose


TARGET = 39
OTHER = 41
BOX = [.1, .1, .5, .5]


def stream(role, frames):
    manifest = {"kind": "manifest", "schema_version": 1, "role": role}
    if role == "predictions":
        manifest["score_floor"] = .2
    rows = [{"kind": "frame", "session_id": "demo", "frame_index": index, "objects": objects}
            for index, objects in sorted(frames.items())]
    return io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in [
        manifest, *rows, {"kind": "end", "records": len(rows)},
    ]))


def test_diagnose_keeps_localization_class_and_admission_distinct():
    actual = {"class_id": TARGET, "box": BOX}
    correct = {**actual, "score": .9}
    wrong = {"class_id": OTHER, "box": BOX, "score": .9}
    references = stream("reference", {i: [actual] if i < 7 else [] for i in range(10)})
    predictions = stream("predictions", {
        0: [correct],
        1: [wrong, {**correct, "box": [.1, .1, .5, .4]}],
        2: [{**correct, "box": [.2, .2, .6, .6]}],
        3: [{**wrong, "box": [.6, .6, .9, .9]}],
        4: [],
        6: [{**correct, "score": .3}],
        7: [correct, correct, wrong],
        8: [wrong],
        10: [correct],
    })
    report = diagnose(references, predictions, class_id=TARGET, min_iou=.5, score_threshold=.4)
    assert report["positive_frames"] == 7
    assert report["positive_outcomes"] == {
        "correct": 1, "wrong_class": 1, "poor_localization": 1,
        "no_overlap": 1, "no_detection": 2, "omitted": 1,
    }
    assert report["negative_outcomes"] == {
        "false_positive": 1, "no_target_prediction": 1, "omitted": 1,
    }
    assert report["negative_false_positive_boxes"] == 2
    assert report["correct_class_also_localized"] == 1
    assert report["confusions"][0]["class_id"] == OTHER
    assert report["unreviewed_prediction_frames"] == 1


def test_diagnose_rejects_floor_mismatch_and_incomplete_extra_predictions():
    with pytest.raises(ValueError, match="score floor"):
        diagnose(stream("reference", {}), stream("predictions", {}),
                 class_id=TARGET, min_iou=.5, score_threshold=.1)
    complete = stream("predictions", {4: []}).getvalue()
    truncated = io.BytesIO(complete.rsplit(b"\n", 2)[0] + b"\n")
    with pytest.raises(ValueError, match="incomplete"):
        diagnose(stream("reference", {}), truncated, class_id=TARGET, min_iou=.5, score_threshold=.4)


def test_diagnose_rejects_multiple_targets_instead_of_double_counting():
    actual = {"class_id": TARGET, "box": BOX}
    with pytest.raises(ValueError, match="zero or one"):
        diagnose(stream("reference", {0: [actual, actual]}), stream("predictions", {}),
                 class_id=TARGET, min_iou=.5, score_threshold=.4)
