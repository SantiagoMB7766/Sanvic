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
