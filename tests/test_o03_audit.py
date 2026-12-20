"""Semantic gates plus negative controls on a separately produced archive."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sqlite3
from contextlib import closing

import numpy as np
import pytest

from sanvic.detection import DetectionSettings, _nms, decode_output
from tools.o03_audit import audit, compare


def test_adjacent_values_do_not_hide_decisions():
    raw = np.zeros((1, 8400, 85), np.float32)
    sample = raw[0, 0]
    sample[:5] = [1, 1, 0, 0, 1]

    def classes():
        return [d.class_id for d in decode_output(raw, (640, 640), (1., 1.), DetectionSettings())]

    sample[5] = np.nextafter(np.float32(.4), np.float32(0))
    assert classes() == []
    sample[5:7] = .4
    assert classes() == [0]
    sample[6] = np.nextafter(sample[5], np.float32(1))
    assert classes() == [1]
    boxes = np.array([[0., 0., 2., 2.], [0., 0., 1., 2.]])
    assert _nms(boxes, np.array([39, 39]), 2, .5) == [0, 1]
    boxes[1, 2] = np.nextafter(1., 2.)
    assert _nms(boxes, np.array([39, 39]), 2, .5) == [0]


@pytest.fixture
def controls():
    def row(i):
        track = dict(index=i, timestamp_ns=i*40_000_000, segment=1, coordinate_mm=[1., 2.])
        return dict(index=i, pts=i*24, ns=i*40_000_000, pixels=str(i),
                    baseline=track, hybrid=deepcopy(track),
                    detections=[dict(class_id=39, label="bottle", score=.8,
                                     box_xyxy=[20., 30., 80., 140.])])
    return {k: ([row(i) for i in range(64)], {"physical": "abstain"}) for k in "ABC"}


def test_small_numeric_delta_is_reported(controls):
    peer = deepcopy(controls)
    peer["A"][0][63]["detections"][0]["score"] += 1e-6
    result = compare(controls, peer)
    assert result["different_scores"] == 1
    assert result["max_score"] == pytest.approx(1e-6)


@pytest.mark.parametrize("change", ["score", "box", "iou", "class", "loss", "track", "coordinate",
                                    "duplicate", "omission", "closure", "pixels"])
def test_no_semantic_or_out_of_budget_change(controls, change):
    peer = deepcopy(controls)
    rows, closure = peer["B"]
    row, det = rows[33], rows[33]["detections"][0]
    if change == "score":
        det["score"] += .000101
    elif change == "box":
        det["box_xyxy"][0] += .01001
    elif change == "iou":
        controls["B"][0][33]["detections"][0]["box_xyxy"][2] = 21.
        det["box_xyxy"][2] = 21.009
    elif change == "class":
        det["class_id"] = 40
    elif change == "loss":
        row["detections"] = []
    elif change == "track":
        row["hybrid"]["segment"] += 1
    elif change == "coordinate":
        row["baseline"]["coordinate_mm"][1] += .01001
    elif change == "duplicate":
        rows[33] = rows[32]
    elif change == "omission":
        rows.pop()
    elif change == "closure":
        closure["physical"] = "crossing"
    else:
        row["pixels"] = "0"*64
    with pytest.raises(ValueError):
        compare(controls, peer)


def test_independent_archive_mutations(tmp_path):
    """Run after a real short campaign. Modify only fresh test copies."""
    location = os.getenv("SANVIC_O03_CONTROL")
    if not location:
        pytest.skip("Explicit generated one-round control required")
    source = Path(location)
    revision = os.environ["SANVIC_O03_REVISION"]
    report, _ = audit(source, revision, sustained=False)
    assert (report["calls"], report["receipts"]) == (192, 195)
    root = tmp_path / "copy"
    shutil.copytree(source, root)
    assert audit(root, revision, sustained=False)[0] == report

    def reject(path, transform):
        target = root / path
        try:
            transform(target)
            with pytest.raises(ValueError):
                audit(root, revision, sustained=False)
        finally:
            shutil.copyfile(source / path, target)

    def change(**fields):
        def mutate(path):
            data = json.loads(path.read_bytes())
            data.update(fields)
            path.write_bytes(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())
        return mutate

    def execute(query):
        def mutate(path):
            with closing(sqlite3.connect(path)) as db:
                assert db.execute(query).rowcount
                db.commit()
        return mutate

    reject("plan.json", change(model="0"*64))
    changed = json.loads((root / "plan.json").read_bytes())["environment"]
    changed["threads"] = 2
    reject("plan.json", change(environment=changed))
    reject("plan.json", change(score_tolerance=.2))
    reject("plan.json", change(sustained=True))
    reject("end.json", change(rounds=2))
    reject("end.json", change(processing=1800*10**9))
    reject("A.mov", lambda path: shutil.copyfile(source / "B.mov", path))
    reject("000A/run.json", change(pid=-1))
    reject("000A/run.json", change(reader_cpu=0))
    reject("000A/seal.json", change(native="0"*64))
    reject("000A/anchor.db", execute("UPDATE anchor SET seal='x'"))
    for sql in ("UPDATE local_delivery SET payload=x'7B7D'", "DELETE FROM receipts WHERE rowid=5",
                "UPDATE receipts SET result='x' WHERE rowid=1",
                "INSERT INTO local_delivery SELECT 'duplicate',payload FROM local_delivery"):
        reject("000A/journal.db", execute(sql))
    assert audit(root, revision, sustained=False)[0] == report
