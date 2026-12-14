"""Transport fixture only: three independently rendered symbol streams, no real actions."""

from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from tools.action_dino_import import import_clips
from tools.action_dino_lab import validate

BASE = 2**53 + 1
STEP = 200_000_000


def generate(root: Path) -> None:
    root.mkdir(mode=0o700)
    rows = []
    for seed, split in enumerate(("train", "dev", "test"), 1):
        rng = np.random.default_rng(seed)
        path = root / f"c{seed}.avi"
        writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"FFV1"),
                                 5, (128, 128))
        assert writer.isOpened()
        frames = []
        # Separate synthetic sources; the alphabet is intentionally easy to distinguish.
        sequence = ("LLLLLLLL....PPPPPPPP....LLLLLLLLPPPPPPPP"
                    if split == "test" else ("....LLLLLLLL....PPPPPPPP" * seed + "........"))
        try:
            for i, symbol in enumerate(sequence):
                image = rng.integers(10, 18, (128, 128, 3), dtype=np.uint8)
                if symbol == "L":
                    cv2.circle(image, (64, 64), 43, (0, 0, 255), -1)
                elif symbol == "P":
                    cv2.rectangle(image, (16, 16), (112, 112), (255, 0, 0), -1)
                else:
                    image[:, ::8] = 255
                writer.write(image)
                frame = dict(index=70 + i, pts=str(BASE + i * STEP))
                if i:
                    frame["edge"] = "covered"
                if split == "test":
                    if i == 12:
                        frame["edge"] = "cut"
                    elif i == 24:
                        del frame["edge"]
                    elif i == 32:
                        frame["edge"] = "reset"
                else:
                    frame["target"] = {"L": "lift", "P": "place"}.get(
                        symbol, ("reach", "slide", "idle")[i % 3])
                frames.append(frame)
        finally:
            writer.release()
        rows.append(dict(clip=f"c{seed}", session=f"s{seed}", group=f"g{seed}", split=split,
                         permit=f"approved:{split}", video=path.name, width=128, height=128,
                         duration=str(BASE + len(frames) * STEP), frames=frames,
                         sha256=sha256(path.read_bytes()).hexdigest()))
    (root / "input.json").write_text(json.dumps(rows))


def test_retry_after_missing_source(tmp_path):
    root = tmp_path / "generated"
    generate(root)
    source = root / "c3.avi"
    missing = source.rename(root / "held")
    output = root / "batch"
    with pytest.raises(ValueError, match="Missing video"):
        import_clips(root / "input.json", output)
    assert not output.exists() and not list(root.rglob("*.bgr"))
    missing.rename(source)
    import_clips(root / "input.json", output)
    clips = json.loads((output / "clips.json").read_bytes())
    validate(clips)
    frames = clips[-1]["frames"]
    assert [f["edge"] for f in frames if f["edge"] != "covered"] == [
        "start", "cut", "uncovered", "reset"]
    assert all("target" not in f and f["index"] == 70 + i and f["pts"] == str(BASE + i * STEP)
               for i, f in enumerate(frames))
    with pytest.raises(FileExistsError):
        import_clips(root / "input.json", output)
