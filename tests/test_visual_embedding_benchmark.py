import csv
from pathlib import Path

import numpy as np
import pytest

from tools.dinov2_lab import DinoV2Embedding
from tools.recognition_lab import _BatchRow, _read_batch
from tools.visual_embedding_benchmark import _accepted, _rank, _score_matrices, _summary


def test_experimental_manifest_budget_does_not_change_default_reader(tmp_path: Path) -> None:
    manifest = tmp_path / "development.csv"
    with manifest.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "split", "group", "label", "path"])
        writer.writerows((f"e{i}", "example", f"g{i}", "cup", f"e{i}.jpg") for i in range(65))
        writer.writerow(("q", "query", "q", "cup", "q.jpg"))
    with pytest.raises(ValueError, match="1–64 examples"):
        _read_batch(manifest)
    examples, queries = _read_batch(manifest, max_examples=512)
    assert (len(examples), len(queries)) == (65, 1)


def test_two_centers_and_nearest_preserve_a_minority_mode() -> None:
    examples = [_BatchRow(str(i), str(i), label, Path(str(i))) for i, label in
                enumerate(["cup", "cup", "cup", "bowl"])]
    support = np.array([[1., 0, 0], [1., 0, 0], [0, 1., 0], [0, .8, .6]])
    query = np.array([[0, 1., 0]])
    prototype, labels, matrices = _score_matrices(examples, support, query)
    assert prototype.predict(query[0], min_similarity=-1, min_margin=0).label == "bowl"
    assert _rank(labels, matrices["mean"][0], "cup")["genuine_gap"] < 0
    for method in ("two_centers", "nearest"):
        rank = _rank(labels, matrices[method][0], "cup")
        assert rank["candidate"] == "cup"
        assert rank["genuine_gap"] == pytest.approx(.2)


def test_ties_at_budget_are_not_broken_by_image_order() -> None:
    rows = [
        {"id": "known", "group": "learned", "expected": "cup", "candidate": "cup", "margin": .9},
        {"id": "u1", "group": "external", "expected": "unknown", "candidate": "cup", "margin": .7},
        {"id": "u2", "group": "external", "expected": "unknown", "candidate": "cup", "margin": .7},
        {"id": "omit", "group": "external", "expected": "cup", "candidate": None, "margin": None},
    ]
    accepted = _accepted(rows, "margin", limit=1, unknown_only=True)
    assert accepted == {"known"}
    assert _accepted(rows[::-1], "margin", limit=1, unknown_only=True) == accepted
    assert _accepted(rows, "margin", limit=1) == accepted
    assert _summary(rows, accepted) == {
        "known": 2, "unknown": 2, "candidate_correct": 1, "correct": 1, "wrong_class": 0,
        "false_acceptance": 0, "known_abstention": 1, "unknown_abstention": 2, "groups": 2,
    }


def test_dino_rejects_wrong_artifact_before_loading_optional_stack(tmp_path: Path) -> None:
    model = tmp_path / "model.safetensors"
    model.write_bytes(b"not the checkpoint")
    with pytest.raises(ValueError, match="size"):
        DinoV2Embedding(model)
