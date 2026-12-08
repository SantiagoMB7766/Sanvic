from pathlib import Path

import cv2
import numpy as np
import pytest

from sanvic.extract_frames import extract_frames


@pytest.fixture
def clip(tmp_path):
    source = tmp_path / "sample.avi"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    if not writer.isOpened():
        writer.release()
        pytest.skip("MJPG encoder unavailable")
    try:
        for i in range(12):
            writer.write(np.full((48, 64, 3), i * 18, dtype=np.uint8))
    finally:
        writer.release()
    return source, tmp_path / "result"


def test_exact_indices_and_pixels(clip):
    source, output = clip
    report = extract_frames(source, output, step=5)
    assert report["decoded_frames_observed"] == 12
    assert report["images_saved"] == 3
    assert sorted(p.name for p in (output / "frames").iterdir()) == [
        f"frame_{i:012d}.png" for i in (0, 5, 10)
    ]
    cap = cv2.VideoCapture(str(source))
    try:
        for i in range(12):
            ok, original = cap.read()
            assert ok
            if i % 5 == 0:
                saved = cv2.imread(str(output / "frames" / f"frame_{i:012d}.png"))
                np.testing.assert_array_equal(original, saved)
    finally:
        cap.release()
    assert report["clean_eof_verified"] is False
    assert report["annotations_reviewed"] is False
    assert report["decode_alignment_verified"] is False


def test_full_extraction_at_limits(clip):
    source, output = clip
    report = extract_frames(source, output, step=1, max_frames=12, max_images=12)
    assert report["images_saved"] == 12
    assert report["png_bytes"] == sum(p.stat().st_size for p in (output / "frames").iterdir())


def test_no_overwrite(clip):
    source, output = clip
    output.mkdir()
    marker = output / "keep"
    marker.write_text("keep")
    with pytest.raises(FileExistsError):
        extract_frames(source, output)
    assert marker.read_text() == "keep"


@pytest.mark.parametrize("kwargs", [
    {"max_frames": 11},
    {"step": 1, "max_images": 2},
    {"max_output_bytes": 1},
    {"max_pixels": 1},
    {"step": 0},
    {"step": True},
])
def test_budgets(clip, kwargs):
    source, output = clip
    with pytest.raises(ValueError):
        extract_frames(source, output, **kwargs)
    assert not output.exists()


@pytest.mark.parametrize("data", [b"", b"not a video"])
def test_invalid_video(tmp_path: Path, data: bytes):
    source = tmp_path / "bad.mp4"
    source.write_bytes(data)
    output = tmp_path / "result"
    with pytest.raises((ValueError, cv2.error)):
        extract_frames(source, output)
    assert not output.exists()
