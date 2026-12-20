import hashlib
import json

import cv2
import numpy as np
import os

import pytest

from sanvic.object_dataset import PredictionWriter
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction
from sanvic.recognition_catalog import RecognitionCatalog
from tools import dino_scene_batch as batch


@pytest.mark.skipif(os.name != "posix", reason="Persistent catalog requires POSIX")
def test_replay_binds_bytes_and_order_and_reuses_extraction(tmp_path, monkeypatch, capsys):
    image = tmp_path / "image.png"
    assert cv2.imwrite(str(image), np.full((100, 100, 3), 42, dtype=np.uint8))
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    manifest = tmp_path / "manifest.json"
    row = dict(image=image.name, sha256=digest, group="tray", review="independent", references=[
        {"box": [0, 0, .5, .5], "label": "botella", "coco": ["bottle"]},
        {"box": [.5, .5, 1, 1], "label": "llave", "coco": None},
    ])
    manifest.write_text(json.dumps({"partition": "development", "scenes": [row]}))
    catalogs = [tmp_path / f"catalog-{i}.json" for i in range(2)]
    unit = np.eye(384, dtype=np.float64)
    for path in catalogs:
        catalog = RecognitionCatalog(path, extractor="dinov2-small")
        catalog.create()
        catalog.add(0, [("botella", unit[0]), ("vaso", unit[1])])
    predictions = tmp_path / "detector.jsonl"

    def export(metadata):
        with predictions.open("w") as handle:
            writer = PredictionWriter(handle, "scene", metadata, score_floor=.4)
            writer.write(0, (ObjectPrediction(ObjectBox(41, Box(0, 0, .5, .5)), .9),))
            writer.finish()

    calls = []

    class Extractor:
        dimension = 384

        def extract(self, crop):
            calls.append(crop.shape)
            return unit[0]

    monkeypatch.setattr(batch, "_catalog_extractor", lambda *a, **k: Extractor())
    out = tmp_path / "annotations"
    args = ["replay", str(manifest), str(predictions), "--weights", "unused",
            "--catalog", str(catalogs[0]), "--catalog", str(catalogs[1]),
            "--min-similarity", ".65", "--min-margin", ".3", "--annotated-dir", str(out)]
    export({})
    with pytest.raises(SystemExit, match="2"):
        batch.main(args)
    assert "same ordered image bytes" in capsys.readouterr().err
    assert not calls and not out.exists()
    export(batch._export_metadata(batch._scenes(manifest)))
    original = predictions.read_bytes()
    assert batch.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert predictions.read_bytes() == original
    assert calls == [(50, 50, 3)] and len(list(out.glob("*.png"))) == 2
    for result in report["frames"][0]["catalogs"]:
        assert result["detections"][0]["detector"]["label"] == "cup"
        assert result["detections"][0]["label"] == "botella"
        assert result["counts"]["corrected_class"] == 1
        assert result["not_localized"] == [1]


def test_pending_scenes_are_not_negatives(tmp_path):
    scene = batch.Scene(tmp_path / "image.jpg", "0" * 64, "tray", "pending", ())
    score = batch._score(scene, {}, [{"status": "accepted"}], set())
    assert score == {"counts": {"unreviewed_proposals": 1}, "pairs": []}
