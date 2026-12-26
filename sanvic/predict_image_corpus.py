"""Run one local detector on a complete prepared image partition."""

import argparse
from collections.abc import Callable
import json
from pathlib import Path
import platform
import struct
import time
from typing import BinaryIO

import cv2
import numpy as np

from .corpus_audit import PARTITIONS
from .corpus_media import _MediaIndex
from .cvat_collection import _prepared_sizes
from .detection import DetectionSettings, ObjectDetector, YoloXDetector
from .images import bgr_frame_size
from .nanodet import NanoDetDetector
from .object_dataset import FrameReader, _write_json, new_output
from .object_evaluation import Box, ObjectBox, ObjectPrediction
from .prepare_image_corpus import (
    PNG_FILE_BYTES as _MAX_FILE_BYTES,
    PNG_PIXELS as _MAX_PIXELS,
    PNG_TOTAL_BYTES as _MAX_TOTAL_BYTES,
    _payload,
    image_sessions,
)
from .resources import peak_rss_bytes


def _check_png_header(payload: bytes, expected: tuple[int, int]) -> None:
    """Check declared PNG dimensions before calling the native decoder."""
    if len(payload) < 33 or payload[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError("Expected a prepared PNG with an IHDR")
    width, height = struct.unpack_from(">II", payload, 16)
    if (width, height) != expected or not 1 <= width * height <= _MAX_PIXELS:
        raise ValueError("PNG dimensions differ from provenance or exceed budget")


def _objects(detector: ObjectDetector, frame: np.ndarray, settings: DetectionSettings) -> list[dict]:
    height, width = bgr_frame_size(frame)
    detections = detector.detect(frame)
    if len(detections) > settings.max_detections:
        raise ValueError("Detector output exceeds configured capacity")
    rows = []
    for item in detections:
        x1, y1, x2, y2 = item.box_xyxy
        prediction = ObjectPrediction(
            ObjectBox(item.class_id, Box(x1 / width, y1 / height, x2 / width, y2 / height)),
            item.score,
        )
        if prediction.object.class_id >= 80 or prediction.score < settings.score_threshold:
            raise ValueError("Detector output exceeds class range or is below export floor")
        box = prediction.object.box
        rows.append({
            "class_id": prediction.object.class_id,
            "box": [box.x1, box.y1, box.x2, box.y2],
            "score": prediction.score,
        })
    return rows


def predict_image_partition(
    manifest: BinaryIO,
    media_index: BinaryIO,
    provenance: BinaryIO,
    annotations: BinaryIO,
    media_root: Path,
    output: Path,
    detector_factory: Callable[[], ObjectDetector],
    *,
    partition: str,
    settings: DetectionSettings = DetectionSettings(),
    max_forwards: int = 1000,
    authorize_test: bool = False,
) -> dict:
    """Publish predictions exclusively after a successful complete run.

    The caller must supply a trusted, stable, authorized collection with
    reviewed labels for exactly the selected partition. Structural checks
    do not establish human review, rights, independence or representativeness.
    The factory is called only after metadata and references validate.
    """
    if (
        partition not in PARTITIONS
        or type(authorize_test) is not bool
        or (partition == "test" and not authorize_test)
        or type(max_forwards) is not int
        or not 1 <= max_forwards <= 1000
    ):
        raise ValueError("Invalid partition, test authorization or forward budget")
    sessions, manifest_sha = image_sessions(manifest)
    sizes, provenance_sha = _prepared_sizes(provenance, sessions)
    index = _MediaIndex(media_index)
    entries = iter(index.entries())
    selected = []
    refs = FrameReader(annotations, "reference")
    reference = next(refs, None)
    for position, (session, size) in enumerate(zip(sessions, sizes)):
        name = f"images/frame_{position:012d}.png"
        if next(entries, None) != (session.session_id, name):
            raise ValueError("Expected canonical prepared image index")
        if session.partition == partition:
            if reference is None or reference.key != (session.session_id, 0):
                raise ValueError("References must cover exactly the selected partition")
            selected.append((session, name, size))
            reference = next(refs, None)
    if next(entries, None) is not None or reference is not None:
        raise ValueError("Extra image index or reference session")
    if not selected or len(selected) > max_forwards:
        raise ValueError("Selected partition is empty or exceeds forward budget")
    root = Path(media_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected an explicit local prepared image directory")
    reference_sha = refs.sha256
    read_bytes = 0
    inference_cpu = inference_wall = 0.0
    peak_before = peak_rss_bytes()
    with new_output(output) as sink:
        cpu, wall = time.process_time(), time.perf_counter()
        detector = detector_factory()
        load_cpu, load_wall = time.process_time() - cpu, time.perf_counter() - wall
        metadata = {
            "study": "prepared_image_partition_v1",
            "partition": partition,
            "manifest_sha256": manifest_sha,
            "media_index_sha256": index.sha256,
            "image_provenance_sha256": provenance_sha,
            "reference_sha256": reference_sha,
            "detector": detector.metadata(),
            "environment": {
                "python": platform.python_version(),
                "numpy": np.__version__,
                "opencv": cv2.__version__,
                "os": platform.system(),
                "architecture": platform.machine(),
                "opencv_threads_reported": cv2.getNumThreads(),
                "opencl": cv2.ocl.useOpenCL(),
            },
            "max_forwards": max_forwards,
            "warmup_forwards": 0,
            "temporal_sequence": False,
        }
        _write_json(sink, {
            "kind": "manifest", "schema_version": 1, "role": "predictions",
            "score_floor": settings.score_threshold, "metadata": metadata,
        })
        for session, name, expected_size in selected:
            payload = _payload(
                root, name, session.video_sha256,
                min(_MAX_FILE_BYTES, _MAX_TOTAL_BYTES - read_bytes),
            )
            read_bytes += len(payload)
            _check_png_header(payload, expected_size)
            frame = cv2.imdecode(
                np.frombuffer(payload, dtype=np.uint8),
                cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION,
            )
            height, width = bgr_frame_size(frame)
            if (width, height) != expected_size:
                raise ValueError("Decoded dimensions differ from preparation provenance")
            del payload
            cpu, wall = time.process_time(), time.perf_counter()
            objects = _objects(detector, frame, settings)
            inference_cpu += time.process_time() - cpu
            inference_wall += time.perf_counter() - wall
            _write_json(sink, {
                "kind": "frame", "session_id": session.session_id,
                "frame_index": 0, "objects": objects,
            })
            del frame, objects
        _write_json(sink, {"kind": "end", "records": len(selected)})
        result = {
            "schema_version": 1,
            **metadata,
            "frames_exported": len(selected),
            "selected_media_bytes": read_bytes,
            "load_cpu_seconds": load_cpu,
            "load_wall_seconds": load_wall,
            "detect_and_normalize_cpu_seconds": inference_cpu,
            "detect_and_normalize_wall_seconds": inference_wall,
            "peak_rss_before_bytes": peak_before,
            "peak_rss_after_bytes": peak_rss_bytes(),
            "selected_media_sha256_checked": True,
            "selected_media_dimensions_checked": True,
            "rights_verified": False,
            "human_review_verified": False,
            "group_independence_verified": False,
            "representativeness_verified": False,
            "energy_measured": False,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("yolox-s", "nanodet"), required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--media-index", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--media-root", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--partition", choices=PARTITIONS, required=True)
    parser.add_argument("--authorize-test", action="store_true")
    parser.add_argument("--max-forwards", type=int, default=1000)
    args = parser.parse_args()
    settings = DetectionSettings()
    detector_class = YoloXDetector if args.model == "yolox-s" else NanoDetDetector

    def factory() -> ObjectDetector:
        return detector_class(args.weights, settings)

    try:
        # CLI runs one model per process; reusable function leaves globals alone.
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        with (
            args.manifest.open("rb") as manifest,
            args.media_index.open("rb") as index,
            args.provenance.open("rb") as provenance,
            args.annotations.open("rb") as annotations,
        ):
            result = predict_image_partition(
                manifest, index, provenance, annotations, args.media_root,
                args.predictions, factory, partition=args.partition,
                settings=settings, max_forwards=args.max_forwards,
                authorize_test=args.authorize_test,
            )
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, RuntimeError, cv2.error):
        parser.exit(1, "Image inference failed; check inputs, model, budgets and destination\n")


if __name__ == "__main__":
    main()
