import json

import cv2
import numpy as np
import pytest

from sanvic.offline_object_recognition import InsufficientDetail
from tools import recognition_lab


class FixtureExtractor:
    dimension = 2

    def __init__(self, _):
        pass

    def extract(self, image):
        value = int(image[0, 0, 0])
        if value == 90:
            raise InsufficientDetail("fixture")
        return {
            10: np.array([1., 0.]), 20: np.array([0., 1.]),
            30: np.array([1., 0.]), 40: np.array([.1, 1.]),
            50: np.array([-1., -.1]), 60: np.array([.1, 1.]),
        }[value]


def write_batch(root, rows):
    manifest = root / "batch.csv"
    manifest.write_text("id,split,group,label,path\n" + "\n".join(rows), encoding="utf-8")
    return manifest


def run_batch(path):
    return recognition_lab.main([
        "--weights", "unused.onnx", "--batch", str(path),
        "--min-similarity", "0.5", "--min-margin", "0.08",
    ])


def test_batch_keeps_abstentions_wrong_known_and_invalid_separate(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(recognition_lab, "MobileNetEmbedding", FixtureExtractor)
    for level in (10, 20, 30, 40, 50, 60, 90):
        assert cv2.imwrite(str(tmp_path / f"{level}.png"), np.full((16, 16, 3), level, np.uint8))
    path = write_batch(tmp_path, [
        "ex1,example,learn,botella,10.png",
        "ex2,example,learn,taza,20.png",
        "q1,query,view,botella,30.png",
        "q2,query,view,botella,40.png",
        "q3,query,view,unknown,50.png",
        "q4,query,more,unknown,60.png",
        "q5,query,more,taza,90.png",
        "q6,query,more,unknown,missing.png",
    ])
    assert run_batch(path) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["outcomes"] == {
        "correct": 1, "wrong_class": 1, "correct_abstention": 1,
        "false_acceptance": 1, "missed_known": 1, "invalid_image": 1,
    }
    assert result["confusion"] == {
        "botella": {"botella": 1, "taza": 1},
        "taza": {"(abstained)": 1},
        "unknown": {"(abstained)": 1, "(invalid)": 1, "taza": 1},
    }
    assert result["coverage"] == .5
    assert result["accepted_precision"] == pytest.approx(1/3)
    assert result["example_groups"] == 1 and result["query_groups"] == 2
    assert result["by_category"]["botella"]["queries"] == 2
    assert result["results"][2]["label"] is None
    assert result["results"][2]["candidate"] == "taza"
    assert result["results"][2]["reason"] == "low_similarity"
    assert result["results"][-2]["reason"] == "insufficient_detail"


@pytest.mark.parametrize(("row", "error"), [
    ("q,query,learn,botella,b.png", "spans examples"),
    ("q,query,query,taza,b.png", "explicitly unknown"),
    ("q,test,query,botella,b.png", "invalid ID, split"),
    ("q,query,query,botella,../b.png", "contained by"),
    ("q,query,query,botella,./a.png", "duplicate ID or image"),
])
def test_batch_rejects_bad_manifests_before_model_load(tmp_path, capsys, row, error):
    path = write_batch(tmp_path, ["e,example,learn,botella,a.png", row])
    with pytest.raises(SystemExit) as exc:
        run_batch(path)
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert error in captured.err and captured.out == ""


def test_batch_rejects_duplicate_bytes_even_under_new_names(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(recognition_lab, "MobileNetEmbedding", FixtureExtractor)
    image = tmp_path / "a.png"
    assert cv2.imwrite(str(image), np.full((16, 16, 3), 10, np.uint8))
    (tmp_path / "b.png").write_bytes(image.read_bytes())
    path = write_batch(tmp_path, ["e,example,learn,botella,a.png", "q,query,other,botella,b.png"])
    with pytest.raises(SystemExit):
        run_batch(path)
    captured = capsys.readouterr()
    assert "query q: duplicate image bytes" in captured.err and captured.out == ""


def test_legacy_single_query_still_accepts_label_equals_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(recognition_lab, "MobileNetEmbedding", FixtureExtractor)
    path = tmp_path / "image=demo.png"
    assert cv2.imwrite(str(path), np.full((16, 16, 3), 10, np.uint8))
    assert recognition_lab.main([
        "--weights", "unused.onnx", "--example", f"botella={path}",
        "--image", str(path), "--compare", str(path),
        "--min-similarity", ".5", "--min-margin", ".08",
    ]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["label"] == "botella" and result["pair_similarity"] == 1
