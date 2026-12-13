"""Contract checks without images, checkpoints, training or a demo server."""

from hashlib import sha256
import json

import numpy as np
import pytest

from tools.action_dino_lab import _reload, _save, predict, validate

BASE = 2**53 + 1


def test_reload_binds_manifest_model_and_blind_bytes(tmp_path):
    head = np.zeros((1921, 3))
    metadata = dict(manifest="a" * 64)
    digest = _save(tmp_path / "head.json", dict(head=head.tolist(), **metadata))
    path = tmp_path / "blind.json"
    blind = _save(path, dict(model=digest, predictions={}))
    seal = tmp_path / "sha256.json"
    _save(seal, {"head.json": digest, "blind.json": blind})
    np.testing.assert_array_equal(_reload(tmp_path, metadata)[0], head)
    with pytest.raises(ValueError, match="Incompatible"):
        _reload(tmp_path, dict(manifest="b" * 64))
    path.write_text(json.dumps(dict(model="b" * 64, predictions={})))
    with pytest.raises(ValueError, match="Digest mismatch"):
        _reload(tmp_path, metadata)
    seal.write_text(json.dumps({"head.json": digest, "blind.json": sha256(path.read_bytes()).hexdigest()}))
    with pytest.raises(ValueError, match="Blind model mismatch"):
        _reload(tmp_path, metadata)


def _clip(split):
    frames = []
    for i, label in enumerate(["idle"] * 5 + ["lift", "place", "reach", "slide"]):
        frame = dict(index=i, pts=str(BASE + i * 200_000_000),
                     edge="covered" if i else "start", status="ok", width=64, height=64,
                     sha256=sha256(f"{split}{i}".encode()).hexdigest())
        if split != "test":
            frame["target"] = label
        frames.append(frame)
    return dict(clip=split, session=split, group=split, split=split, permit=f"approved:{split}",
                duration=str(BASE + 2_000_000_000), frames=frames)


@pytest.fixture
def clips():
    rows = [_clip(split) for split in ("train", "dev", "test")]
    validate(rows)
    return rows


@pytest.mark.parametrize("key", ["session", "group", "sha256"])
def test_leakage(clips, key):
    train, _, test = clips
    if key == "sha256":
        train, test = train["frames"][0], test["frames"][4]
    test[key] = train[key]
    with pytest.raises(ValueError, match="leakage"):
        validate(clips)


def test_blind_and_reviewed_support(clips):
    frame = clips[-1]["frames"][2]
    frame["target"] = "lift"
    with pytest.raises(ValueError, match="exactly"):
        validate(clips)
    del frame["target"]
    clips[0]["frames"][7]["edge"] = "cut"
    with pytest.raises(ValueError, match="reach"):
        validate(clips)


@pytest.mark.parametrize("pts", [str(BASE), str(BASE - 1), BASE + 1, "01"])
def test_reject_invalid_pts(clips, pts):
    clips[1]["frames"][1]["pts"] = pts
    with pytest.raises(ValueError):
        validate(clips)


def test_direction_depends_on_order():
    clip = _clip("test")
    head = np.zeros((6, 3))
    head[4] = [10, -10, 0]  # most recent difference, not appearance
    for sign, decision in ((1, "lift"), (-1, "place")):
        rows = predict(clip, lambda f: np.array([sign * f["index"]]), head)
        assert rows[4]["decision"] == decision
        assert rows[-1]["eof"]["end_ns"] is None


@pytest.mark.parametrize("mode", ["cut", "reset", "uncovered", "omitted", "tie", "background"])
def test_closure_and_state_reset(mode):
    clip = _clip("test")
    frames = clip["frames"]
    if mode == "omitted":
        for frame in frames[6:]:
            frame["index"] += 1
    elif mode in ("cut", "reset", "uncovered"):
        frames[6]["edge"] = mode
    head = np.zeros((6, 3))
    head[0] = [10, 0, -10]

    def extract(frame):
        return np.array([1 if frame["index"] < 6 else (0 if mode == "tie" else -1)])

    rows = predict(clip, extract, head)
    if mode == "background":
        assert rows[6]["result"]["end_ns"] == frames[6]["pts"]
        assert rows[6]["result"]["run"]["action"]["confirmation"]["timestamp_ns"] == frames[5]["pts"]
    else:
        assert (rows[6].get("interrupted") or rows[6]["result"])["end_ns"] is None
        assert rows[7]["decision"] == "warmup"
