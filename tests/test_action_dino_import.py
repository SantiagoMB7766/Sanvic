from copy import deepcopy
from hashlib import sha256
import json
import sys

import cv2
import numpy as np
import pytest

from tools import action_dino_import as importer
from tools import action_dino_lab as lab

BASE = 2**53 + 1
STEP = 100_000_000


def video(root, split="test", channel=0):
    path = root / f"{split}.avi"
    writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"FFV1"),
                             10, (64, 48))
    assert writer.isOpened()
    frames = []
    try:
        for i in range(12):
            image = np.zeros((48, 64, 3), np.uint8)
            image[:, :, channel] = i + 1 if i < 6 else 200 + i
            writer.write(image)
            frame = dict(index=70 + i, pts=str(BASE + i * STEP))
            if i:
                frame["edge"] = "cut" if i == 6 and split == "test" else "covered"
            if split != "test":
                frame["target"] = list(lab.TARGETS)[i % 5]
            frames.append(frame)
    finally:
        writer.release()
    return dict(clip=split, session=split, group=split, split=split, permit=f"approved:{split}",
                duration=str(BASE + 12 * STEP), frames=frames, video=path.name,
                sha256=sha256(path.read_bytes()).hexdigest(), width=64, height=48)


def run(tmp_path, rows):
    plan = tmp_path / "input.json"
    plan.write_text(json.dumps(rows))
    output = tmp_path / "batch"
    importer.import_clips(plan, output)
    return json.loads((output / "clips.json").read_bytes())


def test_generated_cut(tmp_path, monkeypatch):
    rows = [video(tmp_path, split, i) for i, split in enumerate(("test", "train", "dev"))]
    plan = tmp_path / "input.json"
    plan.write_text(json.dumps(rows))
    output = tmp_path / "batch"
    monkeypatch.setattr(sys, "argv", ["import", str(plan), str(output)])
    importer.main()
    clips = json.loads((output / "clips.json").read_bytes())
    lab.validate(clips)
    for original, clip in zip(rows, clips, strict=True):
        assert "video" not in clip
        for i, frame in enumerate(clip["frames"]):
            assert frame["index"] == 70 + i
            assert frame["pts"] == str(BASE + i * STEP)
            if clip["split"] == "test":
                assert "target" not in frame
                expected = np.zeros((48, 64, 3), np.uint8)
                expected[:, :, 0] = i + 1 if i < 6 else 200 + i
                np.testing.assert_array_equal(lab._pixels(output, frame), expected)
            else:
                assert frame["target"] == original["frames"][i]["target"]
    frames = clips[0]["frames"]
    assert [lab._boundary(a, b) for a, b in zip(frames, frames[1:])] == (
        [None] * 5 + ["cut"] + [None] * 5
    )


def test_partial_unknown(tmp_path):
    row = video(tmp_path)
    del row["frames"][2]["edge"]
    row["frames"][4]["status"] = "error"
    row["frames"][-1]["index"] += 1
    clips = run(tmp_path, [row])
    frames = clips[0]["frames"]
    assert [i for i, f in enumerate(frames) if f["edge"] == "uncovered"] == [2, 4, 5, 11]
    assert "sha256" not in frames[4]
    with pytest.raises(ValueError, match="missing usable windows"):
        lab.validate(clips)


@pytest.mark.parametrize("fault", ["target", "pts", "tail", "digest", "duplicate", "cut"])
def test_reject_inconsistent_plan(tmp_path, fault):
    row = video(tmp_path)
    frames = row["frames"]
    if fault == "target":
        frames[6]["target"] = "lift"
    elif fault == "pts":
        frames[3]["pts"] = str(BASE + 3 * STEP + 1)
    elif fault == "tail":
        frames.pop()
    elif fault == "digest":
        row["sha256"] = "0" * 64
    elif fault == "duplicate":
        frames[1]["index"] = frames[0]["index"]
    else:
        frames[0]["edge"] = "cut"
    with pytest.raises(ValueError):
        run(tmp_path, [row])
    assert not (tmp_path / "batch").exists()
    assert not list(tmp_path.rglob("*.bgr"))


def test_mapped_segments_import_without_joining_states(tmp_path, monkeypatch):
    first = video(tmp_path, channel=0)
    second = video(tmp_path, split="dev", channel=1)
    second.update(clip="part2", session="test", group="test", split="test", permit="approved:test",
                  duration=str(BASE + 24*STEP))
    for i, frame in enumerate(second["frames"]):
        frame.update(index=82+i, pts=str(BASE + (12+i)*STEP))
        del frame["target"]
    for row in (first, second):
        frames = row["frames"]
        row["map"] = dict(original="a"*64, sha256=row["sha256"], first=frames[0]["index"],
                          pts=[f["pts"] for f in frames], duration=row["duration"])
    # The lock-only run has no PyAV. Otherwise re-read the actual generated container.
    try:
        import av  # noqa: F401
    except ImportError:
        monkeypatch.setattr(importer, "container_clock", lambda path, *, upright: {
            "pts": [i*STEP for i in range(12)], "width": 64, "height": 48,
        })
    for fault in ("frame", "clock", "overlap", "group", "session", "split", "alias"):
        bad = deepcopy(second)
        rows = [first, bad]
        if fault == "frame":
            bad["frames"][0]["index"] += 1
        elif fault == "clock":
            bad["map"]["pts"][1] = bad["frames"][1]["pts"] = str(BASE+13*STEP+1)
        elif fault == "overlap":
            bad["map"]["first"] -= 1
            for frame in bad["frames"]:
                frame["index"] -= 1
        elif fault in ("group", "session"):
            bad[fault] = "other"
        elif fault == "split":
            bad.update(split="dev", permit="approved:dev", session="dev", group="dev")
            for frame in bad["frames"]:
                frame["target"] = "idle"
        else:
            del bad["map"]
            rows = [first, second, bad | {"clip": "alias"}]
        with pytest.raises(ValueError):
            run(tmp_path, rows)
        assert not (tmp_path / "batch").exists()

    clips = run(tmp_path, [second, first])
    for row, clip in zip((second, first), clips, strict=True):
        assert clip["frames"][0]["edge"] == "start"
        assert clip["duration"] == row["duration"]
        assert [(f["index"], f["pts"]) for f in clip["frames"]] == [
            (f["index"], f["pts"]) for f in row["frames"]]
        assert all("target" not in f for f in clip["frames"])
