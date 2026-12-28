"""Deterministic geometry oracles; no network, weights or corpus required."""
from hashlib import sha256

import numpy as np
import pytest

from sanvic import detection, nanodet
from tools.autolabel.proposals import (
    Engine, _map, _transform, crops, group_proposals, recipe,
)


def proposal(i, rect, model="YOLOX-S", score=.5, seam=False, call=None):
    return {"id": str(i), "box": rect, "pass": i if call is None else call,
            "seam": seam, "score": score, "model": model}


def test_native_coverage():
    plan = list(crops(3840, 2160))
    assert len(plan) == 9
    assert plan[0] == (0, 0, 2160, 3840)
    assert plan[-1] == (912, 2592, 2160, 3840)
    # Independent sweep including both sides of each ownership seam.
    for x in range(0, 2001, 10):
        for y in range(0, 3457, 24):
            assert any(a <= x and b <= y and c >= x+160 and d >= y+384
                       for a, b, c, d in plan[1:])
    assert list(crops(320, 480)) == [(0, 0, 480, 320)]
    assert list(crops(200, 2000)) == [(0, 0, 2000, 200)]


@pytest.mark.parametrize("w,h", [(401, 599), (981, 623), (1280, 720), (640, 640)])
def test_transforms_match_real_adapters(w, h):
    frame = np.zeros((h, w, 3), np.uint8)
    a = _transform("NanoDet", (12, 12, 12+w, 12+h))
    _, (top, left, rh, rw) = nanodet.prepare_input(frame)
    assert a["resized"] == [rw, rh] and a["pad_xy"] == [left, top]
    b = _transform("YOLOX-S", (0, 0, w, h))
    _, (x, y) = detection.prepare_input(frame)
    assert b["resized"] == pytest.approx((w*x, h*y)) and b["pad_xy"] == [0, 0]


def test_edge_and_integer_envelope():
    box = detection.Detection(39, "bottle", .53, (.4, 17.8, 24.9, 100.))
    a = _map(box, (100, 30, 200, 130), 200, 130)
    assert a["box"] == [100, 47, 125, 130] and a["seam"]
    b = _map(box, (0, 0, 100, 100), 200, 100)
    assert b["box"] == [0, 17, 25, 100] and not b["seam"]
    with pytest.raises(ValueError):
        _map(box, (0, 0, 99, 99), 100, 100)


def test_adjacent_objects_and_non_transitive_groups():
    a = proposal(1, [0, 0, 100, 200])
    b = proposal(2, [10, 0, 110, 200])
    c = proposal(3, [20, 0, 120, 200])
    result = group_proposals([a, b, c])
    assert len(result) == 2 and result[0]["duplicates"] == [b]
    assert all(r["suspect"] for r in result)
    d = proposal(4, [1, 0, 101, 200], call=1)
    assert len(group_proposals([a, d])) == 2
    assert all("duplicates" not in p for p in (a, b, c, d))


def test_no_cross_model_score_order():
    a = proposal(1, [12, 4, 114, 204], score=.19)
    b = proposal(2, [10, 0, 110, 200], "NanoDet", .99)
    assert group_proposals([b, a])[0]["duplicates"] == [b]
    a["seam"] = True
    assert group_proposals([a, b])[0]["duplicates"] == [a]
    assert group_proposals([]) == []


def test_adapter_pipeline_preserves_only_target():
    class Net:
        def detect(self, frame):
            return (detection.Detection(39, "bottle", .3, (20., 25., 45., 80.)),
                    detection.Detection(0, "person", .6, (5., 8., 65., 95.)))

    e = object.__new__(Engine)
    e.gate = lambda: None
    e.detectors = {"YOLOX-S": Net(), "NanoDet": Net()}
    frame = np.zeros((500, 300, 3), np.uint8)
    with pytest.raises(ValueError):
        e.predict(frame, "0"*64)
    result = e.predict(frame, sha256(frame).hexdigest())
    assert [s["count"] for s in result["passes"]] == [1, 1]
    p, = result["predictions"]
    assert len(p["duplicates"]) == 1
    assert p["class_id"] == recipe()["class_id"] == 39
