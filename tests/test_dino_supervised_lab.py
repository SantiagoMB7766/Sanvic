import csv

import numpy as np
import os

import pytest

from tools import dino_supervised_lab as lab


def _row(i, partition="validation", label="unknown"):
    return dict(id=str(i), group=f"group-{i}", instance=f"instance-{i}",
                session=f"session-{i}", provenance=f"provenance-{i}", source="collection",
                image_sha256=f"digest-{i}", partition=partition, label=label)


@pytest.mark.parametrize("key", [*lab._GROUPS, "image_sha256"])
def test_partitions_reject_shared_evidence(key):
    a = _row(1, "train", "taza")
    b = dict(_row(2), **{key: a[key]})
    with pytest.raises(ValueError, match=f"{key} crosses partitions"):
        lab._partition([a, b])


def test_only_known_reviewed_data_can_fit():
    with pytest.raises(ValueError, match="unknown distractors"):
        lab._partition([_row(1, "train")])
    with pytest.raises(ValueError, match="only train"):
        lab._partition([_row(1, "test")])


def test_reserved_partition_rejected_before_opening_image(tmp_path):
    row = _row(1, "test")
    row.pop("image_sha256")
    row.update(review="pending", path="does-not-exist.jpg")
    path = tmp_path / "manifest.csv"
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)
    with pytest.raises(ValueError, match="only train"):
        lab.prepare(path, tmp_path / "no-weights", None)


def test_empirical_cut_handles_ties_and_underrepresented_groups():
    rows = [_row(i) for i in range(10)]
    scores = [0.8] * 2 + [0.5] * 8
    assert lab._cut(rows, scores, 0) == 0.8
    assert lab._cut(rows, scores, 10) == 0.8
    assert sum(lab._decision(scores, lab._cut(rows, scores, 20))) == 2
    assert lab._cut([dict(row, group="same") for row in rows], scores, 20) is None


def test_scoring_and_confusion_keep_abstentions_and_unrankable_separate():
    centers = np.eye(2, lab._DIM)
    best, scores = lab._scores(centers, ["libro", "taza"], centers, "prototype", [])
    assert best.tolist() == [0, 1]
    np.testing.assert_array_equal(scores["cosine"], [1, 1])
    rows = [_row(1, label="libro"), _row(2), _row(3, label="taza"), _row(4)]
    report = lab._report(rows, ["libro", "taza", None, None], [True, True, False, False])
    assert report["overall"] == dict(top1=1, correct=1, wrong_class=0, false_acceptance=1,
                                     correct_abstention=1, incorrect_abstention=1,
                                     known=2, unknown=2, accepted=2, coverage=0.5,
                                     accepted_precision=0.5)
    assert report["confusion"]["taza"] == {"(abstained)": 1}
    assert report["top1_confusion"]["taza"] == {"(unrankable)": 1}


def test_json_output_is_private_and_never_overwrites(tmp_path):
    result = tmp_path / "artifact.json"
    lab._write(result, {"score": 1})
    with pytest.raises(FileExistsError):
        lab._write(result, {"score": 2})
    assert lab._json(result) == {"score": 1}


@pytest.mark.skipif(os.name != "posix", reason="Unix permission bits do not describe Windows ACLs")
def test_json_output_posix_permissions(tmp_path):
    result = tmp_path / "artifact.json"
    lab._write(result, {"score": 1})
    assert result.stat().st_mode & 0o077 == 0


def test_supervised_heads_train_and_reproduce_on_separable_embeddings(monkeypatch):
    pytest.importorskip("torch")
    monkeypatch.setitem(lab._SETTINGS, "epochs", 30)
    vectors = np.eye(2, lab._DIM)
    rows = [dict(_row(i, partition, label), vector=vectors[j].tolist())
            for i, (partition, label, j) in enumerate([
                ("train", "libro", 0), ("train", "taza", 1),
                ("validation", "libro", 0), ("validation", "taza", 1),
            ])]
    data = dict(format="dino-supervised-features-1", extractor={}, manifest_sha256="fixture", rows=rows)
    a, b = lab.train(data, 7), lab.train(data, 7)
    for method in lab._METHODS:
        assert a["heads"][method]["layers"] == b["heads"][method]["layers"]
        report = a["heads"][method]["reports"]["validation"]["all_rankable"]
        assert report["overall"]["top1"] == 2
