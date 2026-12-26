"""Prepare explicitly supplied local photographs for offline CVAT review."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
from typing import BinaryIO

import cv2
import numpy as np

from .corpus_audit import CorpusManifest, CorpusSession
from .corpus_media import _MediaIndex
from .images import bgr_frame_size
from .object_dataset import _write_json


# A native preparation must fit the same limits as the image predictor.
PNG_FILE_BYTES = 16 * 1024**2
PNG_TOTAL_BYTES = 256 * 1024**2
PNG_PIXELS = 20_000_000
_NATIVE_COMPRESSION = 3


def _check_native_png(encoded: np.ndarray, image: np.ndarray) -> None:
    """Check the exact encoded payload before publication, one image at a time."""
    if encoded[:8].tobytes() != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Expected a native PNG payload")
    restored = cv2.imdecode(encoded, cv2.IMREAD_UNCHANGED)
    if bgr_frame_size(restored) != image.shape[:2]:
        raise ValueError("Native PNG dimensions changed")
    # Avoid a frame-sized temporary comparison mask at camera resolutions.
    for row in range(0, image.shape[0], 64):
        if not np.array_equal(restored[row:row+64], image[row:row+64]):
            raise ValueError("Native PNG pixels changed")


def image_sessions(stream: BinaryIO, limit: int = 1000) -> tuple[list[CorpusSession], str]:
    """Validate complete one-frame sessions, including duplicates and group leakage."""
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("Invalid image session budget")
    reader = CorpusManifest(stream)
    sessions, fingerprints, groups = [], set(), {}
    for session in reader.sessions():
        if session.frame_count != 1 or len(sessions) >= limit:
            raise ValueError("Expected one frame per session within the image budget")
        if session.video_sha256 in fingerprints:
            raise ValueError("Duplicate image fingerprint")
        fingerprints.add(session.video_sha256)
        if groups.setdefault(session.group_id, session.partition) != session.partition:
            raise ValueError("Image group crosses partitions")
        sessions.append(session)
    assert reader.sha256 is not None
    return sessions, reader.sha256


def _payload(root: Path, relative: str, expected: str, limit: int) -> bytes:
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Image outside explicit source root")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError("Expected a nonempty regular image within byte budget")
        if info.st_size >= sys.maxsize:
            raise ValueError("Image size exceeds addressable read budget")
        # Read the observed size, not the potentially much larger budget.
        payload = handle.read(info.st_size)
        if len(payload) != info.st_size or handle.read(1):
            raise ValueError("Image size changed during read")
    # Decode these exact bytes, not a path that might now refer to other data.
    if len(payload) > limit or hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("Image byte budget or SHA-256 mismatch")
    return payload


def prepare_images(
    manifest: BinaryIO, media_index: BinaryIO, source_root: Path, output: Path, *,
    max_images: int = 1000, max_file_bytes: int = PNG_FILE_BYTES,
    max_total_bytes: int = PNG_TOTAL_BYTES, max_output_bytes: int = 512 * 1024**2,
    max_pixels: int = PNG_PIXELS, max_side: int = 1280, native_png: bool = False,
) -> dict:
    """Write new PNGs and v1 inventories; never create negative annotations.

    Source directories must be trusted and stable. Byte limits apply before
    decoding; pixel limits apply afterwards, not to the native decoder's RAM.
    With native_png, max_side is a rejection limit. Preserve the decoded BGR
    and require the prepared set to fit the image predictor's PNG budgets.
    The collection has no temporal meaning. No downloads or inference occur.
    """
    for n in (max_images, max_file_bytes, max_total_bytes, max_output_bytes,
              max_pixels, max_side):
        if type(n) is not int or not 1 <= n < 2**63:
            raise ValueError("Expected positive integer image budgets")
    if max_images > 1000 or max_side > 8192:
        raise ValueError("Image or output dimension budget too large")
    if type(native_png) is not bool:
        raise ValueError("Expected an explicit native PNG mode")
    if native_png:
        max_pixels = min(max_pixels, PNG_PIXELS)
        max_output_bytes = min(max_output_bytes, PNG_TOTAL_BYTES)
    sessions, manifest_sha = image_sessions(manifest, max_images)
    index = _MediaIndex(media_index)
    paths = []
    entries = iter(index.entries())
    for session in sessions:
        row = next(entries, None)
        if row is None or row[0] != session.session_id:
            raise ValueError("Image index and manifest sessions differ")
        paths.append(row[1])
    if next(entries, None) is not None:
        raise ValueError("Extra image index session")
    root = Path(source_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected an explicit local image directory")
    output = Path(output)
    output.mkdir(exist_ok=False)
    try:
        (output / "images").mkdir()
        read_bytes = written_bytes = 0
        encoded_fingerprints: set[str] = set()
        with (
            (output / "manifest.jsonl").open("x", encoding="utf-8") as inventory,
            (output / "media-index.jsonl").open("x", encoding="utf-8") as media,
            (output / "provenance.jsonl").open("x", encoding="utf-8") as provenance,
        ):
            _write_json(inventory, {"kind": "corpus_manifest", "schema_version": 1})
            _write_json(media, {"kind": "media_index", "schema_version": 1})
            _write_json(provenance, {"kind": "image_preparation", "schema_version": 1,
                                     "source_manifest_sha256": manifest_sha,
                                     "source_index_sha256": index.sha256})
            for number, (session, relative) in enumerate(zip(sessions, paths)):
                payload = _payload(root, relative, session.video_sha256,
                                   min(max_file_bytes, max_total_bytes - read_bytes))
                read_bytes += len(payload)
                # Orientation is deliberately ignored; annotation uses the PNG
                # pixels produced here, not EXIF-dependent display coordinates.
                image = cv2.imdecode(np.frombuffer(payload, np.uint8),
                                     cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
                del payload
                height, width = bgr_frame_size(image)
                if height * width > max_pixels:
                    raise ValueError("Decoded image pixel budget exceeded")
                source_size = [width, height]
                if max(height, width) > max_side:
                    if native_png:
                        raise ValueError("Native image exceeds the side limit")
                    scale = max_side / max(height, width)
                    image = cv2.resize(image, (max(1, round(width * scale)),
                                              max(1, round(height * scale))),
                                       interpolation=cv2.INTER_AREA)
                height, width = bgr_frame_size(image)
                if native_png:
                    ok, encoded = cv2.imencode(
                        ".png", image, [cv2.IMWRITE_PNG_COMPRESSION, _NATIVE_COMPRESSION],
                    )
                else:
                    ok, encoded = cv2.imencode(".png", image)
                if not ok or encoded.nbytes > max_output_bytes - written_bytes:
                    raise ValueError("PNG encoding or byte budget failure")
                if native_png:
                    if encoded.nbytes > PNG_FILE_BYTES:
                        raise ValueError("Native PNG exceeds the per-image byte budget")
                    _check_native_png(encoded, image)
                digest = hashlib.sha256(memoryview(encoded)).hexdigest()
                if digest in encoded_fingerprints:
                    raise ValueError("Different source files produced duplicate PNG bytes")
                encoded_fingerprints.add(digest)
                name = f"images/frame_{number:012d}.png"
                with (output / name).open("xb") as handle:
                    handle.write(memoryview(encoded))
                written_bytes += encoded.nbytes
                _write_json(inventory, {
                    "kind": "session", "session_id": session.session_id,
                    "group_id": session.group_id, "partition": session.partition,
                    "frame_count": 1, "video_sha256": digest,
                })
                _write_json(media, {"kind": "media", "session_id": session.session_id,
                                    "relative_path": name})
                _write_json(provenance, {
                    "kind": "image", "session_id": session.session_id,
                    "source_sha256": session.video_sha256, "png_sha256": digest,
                    "source_size": source_size, "png_size": [width, height],
                })
                # Release large buffers before decoding the next photograph.
                del image, encoded
            for sink in (inventory, media, provenance):
                _write_json(sink, {"kind": "end", "sessions": len(sessions)})
        # An empty reference is incomplete, not a list of negative frames.
        with (output / "unreviewed-reference.jsonl").open("x", encoding="utf-8") as sink:
            _write_json(sink, {"kind": "manifest", "schema_version": 1, "role": "reference"})
            _write_json(sink, {"kind": "end", "records": 0})
        report = {
            "schema_version": 1, "scope": "offline_image_preparation",
            "images": len(sessions), "source_bytes": read_bytes, "png_bytes": written_bytes,
            "max_side": max_side, "opencv_version": cv2.__version__,
            "opencv_threads_reported": cv2.getNumThreads(),
            "orientation": "ignore_exif_annotate_prepared_png",
            "temporal_sequence": False, "annotations_reviewed": False,
            "rights_verified": False, "group_independence_verified": False,
        }
        if native_png:
            report.update(native_bgr_verified=True, png_compression=_NATIVE_COMPRESSION)
        with (output / "preparation.json").open("x", encoding="utf-8") as sink:
            json.dump(report, sink, indent=2, allow_nan=False)
            sink.write("\n")
        return report
    except BaseException:
        shutil.rmtree(output)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--media-index", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--opencv-threads", type=int, default=1)
    parser.add_argument("--native-png", action="store_true",
                        help="Verify decoded BGR, reject resizing and enforce predictor PNG budgets")
    for name, default in (("max-images", 1000), ("max-file-bytes", PNG_FILE_BYTES),
                          ("max-total-bytes", PNG_TOTAL_BYTES),
                          ("max-output-bytes", 512 * 1024**2),
                          ("max-pixels", PNG_PIXELS), ("max-side", 1280)):
        parser.add_argument("--" + name, type=int, default=default)
    args = parser.parse_args()
    try:
        if not 1 <= args.opencv_threads <= 64:
            raise ValueError("Invalid OpenCV thread request")
        # This CLI owns its process. The reusable prepare_images API leaves
        # the caller's global OpenCV setting untouched.
        cv2.setNumThreads(args.opencv_threads)
        with args.manifest.open("rb") as manifest, args.media_index.open("rb") as index:
            report = prepare_images(manifest, index, args.source_root, args.output,
                **{name: getattr(args, name) for name in (
                    "max_images", "max_file_bytes", "max_total_bytes", "max_output_bytes",
                    "max_pixels", "max_side", "native_png")})
    except (ValueError, OSError, cv2.error):
        parser.exit(1, "Image preparation failed; check inputs, budgets and new destination\n")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
