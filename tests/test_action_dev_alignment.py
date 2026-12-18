"""Generated metadata and diagnostic weights. No video or real permissions."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

import numpy as np
import pytest

from sanvic.offline_action_evaluation import ActionTrial, ReferenceAction
from sanvic.temporal import Interval
from tools.action_dev_alignment import evaluate_dev_actions, replay_dev_trials
from tools.action_dino_lab import predict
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


def generated_run(root, key="a"):
    row, _, _ = example(root, key)
    row["session"] = "session" + key
    row["duration"] = str(START + 10 * 100_000_000)
    row["frames"] = [
        dict(index=i, pts=str(START + i * 100_000_000), target="idle",
             edge="covered" if i else "start") for i in range(10)
    ]
    clip = _plan(row, root)[0]
    for i, frame in enumerate(clip["frames"]):
        frame["sha256"] = sha256(f"{key}{i}".encode()).hexdigest()
    head = np.zeros((1921, 3))
    head[0, 0] = 10
    head[-1, 2] = 4

    def feature(frame):
        vector = np.zeros(384)
        vector[0] = float(frame["index"] < 8)
        return vector

    return row, clip, predict(clip, feature, head)


def replay(root, runs, callback, *, mutate=None, wrong_pin=False):
    source, prepared, predictions = (root / f"{name}.json" for name in ("input", "clips", "dev"))
    result = {"model": "f"*64, "predictions": {c["clip"]: records for _, c, records in runs}}
    if mutate:
        mutate(result)
    digest = save(predictions, result)
    return replay_dev_trials(
        source, prepared, predictions,
        source_sha=save(source, [r for r, _, _ in runs]),
        prepared_sha=save(prepared, [c for _, c, _ in reversed(runs)]),
        predictions_sha="0"*64 if wrong_pin else digest, head_sha="f"*64,
        load_references=callback,
    )


def test_replay_preserves_session_and_never_uses_training_targets(tmp_path):
    run = generated_run(tmp_path)
    span = Interval(START + 400_000_000, START + 800_000_000)
    full = Interval(START, START + 1_000_000_000)
    refs = {"sessiona": ((full,), (ReferenceAction(0, span),))}
    trial, = replay(tmp_path, [run], lambda: refs)
    assert trial.session == "sessiona" and trial.group == "a"
    assert trial.reference == refs["sessiona"][1]
    assert len(trial.predicted) == 1 and trial.predicted[0].span == span
    assert trial.predicted[0].confirmation_ns == START + 600_000_000
    assert trial.observed[0].start_ns == span.start_ns
    assert trial.observed[-1].end_ns == START + 900_000_000
    assert evaluate(tmp_path, [run[0]], [run[1]], [trial])["one"][0].counts.tp == 1


@pytest.mark.parametrize("damage", [
    lambda e: e.update(model="0"*64),
    lambda e: e["predictions"].pop("b"),
    lambda e: e["predictions"].update(extra=[]),
    lambda e: e["predictions"]["b"].pop(),
    lambda e: e["predictions"]["b"][-1].update(eof={}),
    lambda e: e["predictions"]["b"][9].update(pts=str(START+900_000_001)),
    lambda e: e["predictions"]["b"][4].update(scores=[0, 1, 0]),
    lambda e: e["predictions"]["b"][7].update(block=True),
    lambda e: e["predictions"]["b"][8].update(result=None),
])
def test_bad_last_clip_prevents_reference_access(tmp_path, damage):
    runs = [generated_run(tmp_path), generated_run(tmp_path, "b")]
    with pytest.raises(ValueError):
        replay(tmp_path, runs, lambda: pytest.fail("reference read too early"), mutate=damage)


def test_wrong_pin_or_reference_scope(tmp_path):
    runs = [generated_run(tmp_path)]
    with pytest.raises(ValueError, match="digest"):
        replay(tmp_path, runs, lambda: pytest.fail("reference read too early"), wrong_pin=True)
    with pytest.raises(ValueError, match="sessions"):
        replay(tmp_path, runs, lambda: {"a": ((), ())})
    with pytest.raises(ValueError, match="lift/place"):
        replay(tmp_path, runs, lambda: {"sessiona": ((FULL,), (ReferenceAction(2, FULL),))})
