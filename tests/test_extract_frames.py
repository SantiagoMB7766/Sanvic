from pathlib import Path
import hashlib
import io
import json
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import pytest

from sanvic.extract_frames import extract_frames
from sanvic.corpus_media import verify_media
from sanvic.corpus_preflight import CorpusRequirements, check_corpus
from sanvic.cvat_import import convert_images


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


@pytest.mark.parametrize("step,missing,negatives", [(1, 0, 1), (5, 9, 0)])
def test_extraction_to_reviewed_cvat_and_corpus_preserves_annotation_gaps(
    clip, step, missing, negatives
):
    source, output = clip
    extracted = extract_frames(source, output, step=step)
    # This artificial clip contains only uniform gray frames: no people.
    # Simulate reviewing each saved image as a class-0 negative in CVAT.
    names = sorted((output / "frames").iterdir())
    root = ET.fromstring(
        '<annotations><version>1.1</version><meta><task>'
        '<mode>annotation</mode><flipped>False</flipped>'
        f'<size>{len(names)}</size></task></meta></annotations>'
    )
    for image_id, path in enumerate(names):
        height, width = cv2.imread(str(path)).shape[:2]
        ET.SubElement(root, "image", {
            "id": str(1000 + image_id), "name": path.name,
            "width": str(width), "height": str(height),
        })
    annotations = io.StringIO()
    imported = convert_images(
        io.BytesIO(ET.tostring(root)), annotations, session_id="local-clip",
        frame_count=extracted["decoded_frames_observed"],
        class_map={"person": 0}, reviewed=True,
    )
    assert imported["missing_annotation_frames"] == missing

    def jsonl(*rows):
        return io.BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in rows))

    manifest = jsonl(
        {"kind": "corpus_manifest", "schema_version": 1},
        {"kind": "session", "session_id": "local-clip", "group_id": "local-clip",
         "partition": "test", "frame_count": 12,
         "video_sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
        {"kind": "end", "sessions": 1},
    )
    media_index = jsonl(
        {"kind": "media_index", "schema_version": 1},
        {"kind": "media", "session_id": "local-clip", "relative_path": source.name},
        {"kind": "end", "sessions": 1},
    )
    verified = verify_media(manifest, media_index, source.parent)
    assert verified["media_bytes_verified"] is True
    assert verified["decode_alignment_verified"] is False
    assert verified["rights_verified"] is False
    manifest.seek(0)
    checked = check_corpus(
        manifest, io.BytesIO(annotations.getvalue().encode()),
        CorpusRequirements((0,), partitions=("test",), min_groups=1,
                           min_positive_sessions=1, min_negative_sessions=1),
    )
    totals = checked["audit"]["partitions"]["test"]
    assert totals["missing_annotation_frames"] == missing
    assert totals["negative_sessions"] == negatives
    codes = {failure["code"] for failure in checked["failures"]}
    assert ("annotations_incomplete" in codes) == bool(missing)
    # Neither a negative-only clip nor a sparse export supplies positives.
    assert "positive_sessions_below_minimum" in codes
    assert checked["structural_requirements_met"] is False
