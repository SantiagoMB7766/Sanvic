import json

import cv2
import numpy as np
import os

import pytest

from sanvic.object_dataset import PredictionWriter
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction
from sanvic.recognition_catalog import RecognitionCatalog
from tools import dino_scene_lab


def _prediction(box, class_id=39):
    return ObjectPrediction(ObjectBox(class_id, Box(*box)), .8)


def _write_export(path, detections):
    with path.open("w") as handle:
        writer = PredictionWriter(handle, "scene", {}, score_floor=.4)
        writer.write(0, detections)
        writer.finish()


@pytest.fixture
def scene(tmp_path):
    if os.name != "posix":
        pytest.skip("Persistent catalog requires POSIX")
    frame = np.ones((100, 200, 3), dtype=np.uint8)
    frame[:, :100] = 4
    image = tmp_path / "scene.png"
    assert cv2.imwrite(str(image), frame)
    path = tmp_path / "catalog.json"
    catalog = RecognitionCatalog(path, extractor="dinov2-small")
    catalog.create()
    unit = np.eye(384, dtype=np.float64)
    catalog.add(0, [("botella", unit[0]), ("vaso", unit[1])])
    predictions = tmp_path / "prediction.jsonl"
    args = [
        "--image", str(image), "--predictions", str(predictions), "--catalog", str(path),
        "--weights", "unused", "--session", "scene", "--min-similarity", ".65", "--min-margin", ".3",
    ]
    return args, predictions


def test_scene_retains_all_boxes_and_keeps_detector_and_semantics_separate(
    scene, monkeypatch, tmp_path, capsys,
):
    args, predictions = scene
    _write_export(predictions, (
        _prediction((.025, .02, .25, .6), class_id=41),  # COCO cup, semantically bottle
        _prediction((.5, 0, 1, .4)),              # ambiguous
        _prediction((0, .6, .3, 1)),              # unknown
        _prediction((.5, .5, .52, .6)),           # too small
        _prediction((.6, .5, 1, 1)),              # technical error
        _prediction((.1, 0, .6, 1), class_id=0),  # skip person
    ))
    vectors = np.eye(384, dtype=np.float64)
    outputs = iter((vectors[0], .8 * vectors[0] + .6 * vectors[1],
                    .6 * vectors[0] + .8 * vectors[2], None))
    shapes = []

    class Extractor:
        def extract(self, crop):
            shapes.append(crop.shape[:2])
            assert crop[0, 0, 0] in (1, 4)
            vector = next(outputs)
            if vector is None:
                raise RuntimeError("error while extracting")
            return vector

    monkeypatch.setattr(dino_scene_lab, "_catalog_extractor", lambda *a, **k: Extractor())
    overlay = tmp_path / "overlay.png"
    assert dino_scene_lab.main([*args, "--annotated", str(overlay)]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["catalog_revision"] == 1
    assert shapes == [(58, 45), (40, 100), (40, 60), (50, 80)]
    rows = result["detections"]
    assert [row["index"] for row in rows] == list(range(6))
    assert [row["status"] for row in rows] == [
        "accepted", "ambiguous", "unknown", "invalid_crop", "error", "skipped",
    ]
    assert rows[0]["detector"]["label"] == "cup"
    assert rows[0]["label"] == "botella"
    assert rows[1]["candidate"] == "botella" and rows[1]["reason"] == "low_margin"
    assert rows[4]["classify_ns"] is None
    assert cv2.imread(str(overlay)).shape[:2] == (276, 650)


def test_empty_frame_is_not_missing_frame_or_incomplete_export(scene, monkeypatch, capsys):
    args, predictions = scene
    _write_export(predictions, ())

    def unexpected(*args, **kwargs):
        pytest.fail("no model needed for an empty export; malformed exports must fail earlier")

    monkeypatch.setattr(dino_scene_lab, "_catalog_extractor", unexpected)
    assert dino_scene_lab.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["detections"] == [] and report["model_load_ns"] is None
    with pytest.raises(SystemExit, match="2"):
        dino_scene_lab.main([*args, "--frame", "1"])
    assert "requested frame is absent" in capsys.readouterr().err
    predictions.write_text("".join(predictions.read_text().splitlines(keepends=True)[:-1]))
    with pytest.raises(SystemExit, match="2"):
        dino_scene_lab.main(args)
    assert "incomplete" in capsys.readouterr().err


def test_bad_box_and_existing_overlay_fail_without_partial_publication(scene, tmp_path, capsys):
    args, predictions = scene
    _write_export(predictions, (_prediction((0, 0, 1, 1)),))
    predictions.write_text(predictions.read_text().replace("[0,0,1,1]", "[0,0,2,1]"))
    overlay = tmp_path / "overlay.png"
    with pytest.raises(SystemExit, match="2"):
        dino_scene_lab.main([*args, "--annotated", str(overlay)])
    assert "positive-area normalized xyxy" in capsys.readouterr().err
    assert not overlay.exists()

    _write_export(predictions, ())
    overlay.write_bytes(b"untouched")
    with pytest.raises(SystemExit, match="2"):
        dino_scene_lab.main([*args, "--annotated", str(overlay)])
    assert overlay.read_bytes() == b"untouched"
