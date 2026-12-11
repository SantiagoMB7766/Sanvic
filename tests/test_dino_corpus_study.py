import csv
import hashlib
from pathlib import Path

import numpy as np
import pytest

from tools import dino_corpus_study as study
from tools.recognition_lab import _BatchRow


def _batch(root: Path, name: str, rows: list[tuple[str, str, str, str, str]]) -> str:
    file = root / f"{name}.csv"
    with file.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "split", "group", "label", "path"])
        writer.writerows(rows)
    return f"{name}={file}"


def test_study_checks_split_across_stages(tmp_path: Path) -> None:
    for name in ("bottle", "cup", "cup2", "query"):
        (tmp_path / name).write_text(name)
    baseline = [("b", "example", "b", "bottle", "bottle"), ("c", "example", "g", "cup", "cup"),
                ("q", "query", "q", "cup", "query")]
    after = [("b", "example", "b", "bottle", "bottle"), ("c", "example", "g2", "cup", "cup"),
             ("q", "query", "q", "cup", "query")]
    a = _batch(tmp_path, "old", baseline)
    with pytest.raises(ValueError, match="role, group, or image changed"):
        study._read_stages([a, _batch(tmp_path, "changed", after)])
    after[1] = ("c2", "example", "g2", "cup", "cup2")
    after[2] = ("q2", "query", "g", "cup", "query")
    with pytest.raises(ValueError, match="group spans"):
        study._read_stages([a, _batch(tmp_path, "crossed", after)])


def test_cache_shares_verified_bytes_not_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Double:
        dimension = 384
        counted = 0

        def extract(self, image):
            self.counted += 1
            return image

    extractor = Double()
    result = np.ones(384)
    monkeypatch.setattr(study, "_decode_image", lambda _raw: result)
    digest = hashlib.sha256(b"same").digest()
    paths = [tmp_path / n for n in ("one", "two")]
    for path in paths:
        path.write_bytes(b"same")
    cache = study._Embeddings(extractor)
    for path in paths:
        image = study._Image(_BatchRow("i", "g", "cup", path), digest)
        assert cache.get(image) is result
    assert extractor.counted == 1
    paths[0].write_bytes(b"changed")
    with pytest.raises(ValueError, match="crop bytes changed"):
        study._Embeddings(extractor).get(study._Image(_BatchRow("i", "g", "cup", paths[0]), digest))


def test_query_can_use_a_revised_reference_but_not_conflicting_known_labels(tmp_path: Path) -> None:
    for name in ("bottle", "cup", "plate", "query"):
        (tmp_path / name).write_text(name)
    support = [("b", "example", "b", "bottle", "bottle"),
               ("c", "example", "c", "cup", "cup")]
    plate = [("p", "example", "p", "plate", "plate")]
    unknown = [("q", "query", "q", "unknown", "query")]
    known = [("q", "query", "q", "plate", "query")]
    enrolled = _batch(tmp_path, "enrolled", support + plate + known)
    assert len(study._read_stages([_batch(tmp_path, "old", support + unknown), enrolled])) == 2
    wrong = [("q", "query", "q", "cup", "query")]
    with pytest.raises(ValueError, match="reference label changed"):
        study._read_stages([_batch(tmp_path, "inconsistent", support + wrong), enrolled])


def test_report_preserves_abstentions_and_joint_cut() -> None:
    rows = [
        {"id": "a", "group": "g1", "expected": "cup", "candidate": "cup",
         "similarity": .7, "margin": .2},
        {"id": "b", "group": "g1", "expected": "cup", "candidate": "cup",
         "similarity": .7, "margin": .1},
        {"id": "c", "group": "g2", "expected": "unknown", "candidate": "bottle",
         "similarity": .5, "margin": .2},
        {"id": "d", "group": "g2", "expected": "unknown", "candidate": None,
         "similarity": None, "margin": None},
    ]
    report = study._outcomes(rows, .5, .15)["policies"]
    assert report["similarity"]["overall"]["correct"] == 2
    assert report["margin"]["overall"]["false_acceptance"] == 1
    both = report["both"]
    assert both["overall"]["accepted_precision"] == 1
    assert both["overall"]["coverage"] == .25
    assert both["confusion"]["cup"] == {"cup": 1, "(abstained)": 1}
    assert both["by_group"]["g2"]["unknown_abstention"] == 2
