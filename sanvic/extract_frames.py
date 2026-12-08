"""Extract local authorized video frames for offline CVAT annotation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

import cv2


def positive(value: str) -> int:
    n = int(value)
    if n <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return n


def snapshot(path: Path) -> tuple[int, int, int, int, int]:
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def extract_frames(
    source: Path,
    output: Path,
    *,
    step: int = 15,
    max_frames: int = 18000,
    max_images: int = 1000,
    max_output_bytes: int = 512 * 1024**2,
    max_pixels: int = 3840 * 2160,
) -> dict[str, object]:
    """Extract PNGs with original zero-based decoded indices; never overwrite."""
    for value in (step, max_frames, max_images, max_output_bytes, max_pixels):
        if type(value) is not int or value <= 0:
            raise ValueError("limits and step must be positive integers")
    source = source.resolve(strict=True)
    if not source.is_file() or source.suffix.lower() not in {
        ".mp4", ".avi", ".mov", ".mkv", ".m4v", ".webm"
    }:
        raise ValueError("expected a regular local video file")
    before = snapshot(source)
    if before[2] == 0:
        raise ValueError("empty source")
    output.mkdir(exist_ok=False)
    cap = None
    try:
        images = output / "frames"
        images.mkdir()
        cap = cv2.VideoCapture(str(source))
        if not cap.isOpened():
            raise ValueError("cannot open video")
        decoded = saved = written_bytes = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break  # Backend may conflate EOF and decoding failure.
            if decoded >= max_frames:
                raise ValueError("decoded frame budget exceeded")
            if (
                frame is None or frame.ndim != 3 or frame.shape[2] != 3
                or frame.size == 0 or frame.dtype.name != "uint8"
            ):
                raise ValueError("invalid BGR frame")
            if frame.shape[0] * frame.shape[1] > max_pixels:
                raise ValueError("pixel budget exceeded")
            if decoded % step == 0:
                if saved >= max_images:
                    raise ValueError("image budget exceeded")
                ok, encoded = cv2.imencode(".png", frame)
                if not ok:
                    raise ValueError("PNG encoding failed")
                size = int(encoded.nbytes)
                if written_bytes + size > max_output_bytes:
                    raise ValueError("PNG byte budget exceeded")
                with (images / f"frame_{decoded:012d}.png").open("xb") as handle:
                    handle.write(memoryview(encoded))
                written_bytes += size
                saved += 1
            decoded += 1
        if decoded == 0:
            raise ValueError("no decoded frames")
        if snapshot(source) != before:
            raise ValueError("source changed during extraction")
        report = {
            "schema_version": 1,
            "scope": "exploratory_frame_extraction",
            "decoded_frames_observed": decoded,
            "images_saved": saved,
            "frame_step": step,
            "png_bytes": written_bytes,
            "opencv_version": cv2.__version__,
            "termination": "read_returned_false",
            "clean_eof_verified": False,
            "decode_alignment_verified": False,
            "rights_verified": False,
            "group_independence_verified": False,
            "annotations_reviewed": False,
        }
        with (output / "session.json").open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write("\n")
        return report
    except BaseException:
        # Use a private, trusted directory without concurrent modifications.
        if cap is not None:
            cap.release()
            cap = None
        shutil.rmtree(output)
        raise
    finally:
        if cap is not None:
            cap.release()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--step", type=positive, default=15)
    parser.add_argument("--max-frames", type=positive, default=18000)
    parser.add_argument("--max-images", type=positive, default=1000)
    parser.add_argument("--max-output-bytes", type=positive, default=512 * 1024**2)
    parser.add_argument("--max-pixels", type=positive, default=3840 * 2160)
    args = parser.parse_args()
    try:
        report = extract_frames(
            args.video, args.output, step=args.step, max_frames=args.max_frames,
            max_images=args.max_images, max_output_bytes=args.max_output_bytes,
            max_pixels=args.max_pixels,
        )
    except (OSError, ValueError, cv2.error):
        print("Frame extraction failed; check input, budgets and destination.", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
