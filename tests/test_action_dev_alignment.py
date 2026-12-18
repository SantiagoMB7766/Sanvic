"""Generated metadata only. No video, weights, or real permissions."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from sanvic.offline_action_evaluation import ActionTrial, ReferenceAction
from sanvic.temporal import Interval
from tools.action_dev_alignment import evaluate_dev_actions
from tools.action_dino_import import _plan

START = 2**53 + 1
END = START + 40
FULL = Interval(START, START + 30)


def example(root, key="a", split="dev"):
    row = dict(clip=key, session=key, group=key, split=split, permit="approved:" + split,
               video=key + ".avi", sha256=key * 64, width=32, height=32, duration=str(END),
               frames=[dict(index=i, pts=str(START + i*10), target="idle",
                            edge="covered" if i else "start") for i in range(4)])
    clip = _plan(row, root)[0]
    for i, frame in enumerate(clip["frames"]):
        frame["sha256"] = sha256(f"{key}{i}".encode()).hexdigest()
    trial = ActionTrial(key, key, END, (FULL,), (FULL,), (ReferenceAction(0, FULL),), ())
    return row, clip, trial


def save(path, records):
    payload = json.dumps(records).encode()
    path.write_bytes(payload)
    return sha256(payload).hexdigest()


def evaluate(root, rows, clips, trials, *, original=None, digest=None, other=None):
    source, prepared = root / "input.json", root / "clips.json"
    first, second = save(source, rows), save(prepared, clips)
    return evaluate_dev_actions(
        source, prepared, source_sha=first, prepared_sha=second,
        methods={"one": (first, second, iter(trials)),
                 "two": (original or first, digest or second, iter(trials if other is None else other))},
    )


def test_order_independent_join_preserves_losses(tmp_path):
    a, b, x = example(tmp_path)
    c, d, y = example(tmp_path, "b")
    e, f, _ = example(tmp_path, "c", "train")
    result = evaluate(tmp_path, [a, c, e], [f, d, b], [x, y],
                      other=[y, replace(x, observed=())])
    assert result["one"][0].observed_ns == 60
    assert result["two"][0].observed_ns == 30
    assert result["two"][0].counts.fn == 2


@pytest.mark.parametrize("change", ["pts", "group", "duration", "target", "edge", "clip", "index"])
def test_same_size_batch_wrong_clock_or_identity(tmp_path, change):
    row, clip, trial = example(tmp_path)
    if change in ("group", "duration", "clip"):
        clip[change] = str(END + 1) if change == "duration" else "other"
    else:
        clip["frames"][1][change] = dict(pts=str(START+11), target="lift",
                                         edge="reset", index=9)[change]
    with pytest.raises(ValueError):
        evaluate(tmp_path, [row], [clip], [trial])


@pytest.mark.parametrize("edge", ["cut", "reset", "uncovered"])
def test_cannot_bridge_source_gap(tmp_path, edge):
    row, clip, trial = example(tmp_path)
    row["frames"][2]["edge"] = clip["frames"][2]["edge"] = edge
    with pytest.raises(ValueError, match="coverage"):
        evaluate(tmp_path, [row], [clip], [trial])
    split = replace(trial, observed=(Interval(START, START+10), Interval(START+20, START+30)))
    assert evaluate(tmp_path, [row], [clip], [split])["one"][0].observed_ns == 20


def test_reject_shifted_or_unbound_trials(tmp_path):
    row, clip, trial = example(tmp_path)
    for wrong in ([], [trial, trial], [replace(trial, session="other")],
                  [replace(trial, group="other")], [replace(trial, duration_ns=END+1)],
                  [replace(trial, observed=(Interval(0, 30),))],
                  [replace(trial, observed=(Interval(START, END),))]):
        with pytest.raises(ValueError):
            evaluate(tmp_path, [row], [clip], [trial], other=wrong)
    with pytest.raises(ValueError, match="another batch"):
        evaluate(tmp_path, [row], [clip], [trial], original="0"*64)
    with pytest.raises(ValueError, match="another batch"):
        evaluate(tmp_path, [row], [clip], [trial], digest="0"*64)


def test_separate_splits_and_source_identity(tmp_path):
    a, b, trial = example(tmp_path)
    c, d, _ = example(tmp_path, "c", "train")
    with pytest.raises(ValueError, match="Repeated source"):
        evaluate(tmp_path, [a, dict(c, sha256=a["sha256"])], [b, d], [trial])
    with pytest.raises(ValueError, match="Split leakage"):
        evaluate(tmp_path, [a, dict(c, group="a")], [b, d], [trial])
    with pytest.raises(ValueError, match="No DEV"):
        evaluate(tmp_path, [c], [d], [])
    with pytest.raises(ValueError, match="TRAIN/DEV"):
        evaluate(tmp_path, [dict(a, split="test")], [b], [trial])
    other = deepcopy(d)
    other["frames"][0]["sha256"] = b["frames"][0]["sha256"]
    with pytest.raises(ValueError, match="Split leakage"):
        evaluate(tmp_path, [a, c], [b, other], [trial])


def test_pinned_input_and_duplicate_fields(tmp_path):
    path = tmp_path / "input.json"
    data = b'[{"split":"dev","split":"train"}]'
    path.write_bytes(data)
    for digest, reason in (("0"*64, "digest"), (sha256(data).hexdigest(), "Duplicate")):
        with pytest.raises(ValueError, match=reason):
            evaluate_dev_actions(path, path, source_sha=digest, prepared_sha=digest, methods={})


def test_multiple_clips_cannot_be_silently_spliced(tmp_path):
    a, b, trial = example(tmp_path)
    c, d, _ = example(tmp_path, "b")
    c["session"] = d["session"] = "a"
    c["group"] = d["group"] = "a"
    with pytest.raises(ValueError, match="Multiple DEV"):
        evaluate(tmp_path, [a, c], [b, d], [trial])


def test_reject_inconsistent_original_map(tmp_path):
    row, clip, trial = example(tmp_path)
    pts = [item["pts"] for item in row["frames"]]
    row["map"] = dict(original="f"*64, sha256=row["sha256"], first=0, pts=pts, duration=str(END))
    assert evaluate(tmp_path, [row], [clip], [trial])["one"][0].observed_ns == 30
    pts[2] = str(START + 21)
    with pytest.raises(ValueError, match="mapa PTS"):
        evaluate(tmp_path, [row], [clip], [trial])
