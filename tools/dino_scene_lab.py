"""Classify crops from a completed offline detector export for one local image."""

import argparse
import hashlib
import io
import json
import math
import os
import tempfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter_ns

import cv2
import numpy as np

from sanvic.detection import COCO_LABELS
from sanvic.object_dataset import FrameReader
from sanvic.object_evaluation import Box, ObjectPrediction
from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import InsufficientDetail, InvalidCrop, recognize
from sanvic.recognition_catalog import DINOV2_ID, DINOV2_REVISION, DINOV2_SHA256, RecognitionCatalog
from sanvic.resources import peak_rss_bytes
from tools.recognition_lab import (
    _ImageExtractor,
    _add_thresholds,
    _catalog_extractor,
    _check_thresholds,
    _decode_image,
    _read_local,
    _set_opencv,
)

_MAX_FILE = 16 * 1024 * 1024
_MAX_EDGE = 4096
_MIN_EDGE = 16


def _read_predictions(
    payload: bytes, session: str, index: int,
) -> tuple[tuple[ObjectPrediction, ...], float | None]:
    reader = FrameReader(io.BytesIO(payload), "predictions", max_boxes=50)
    selected = None
    for row in reader:
        if row.key == (session, index):
            selected = row
    if selected is None:
        raise ValueError("requested frame is absent from the completed prediction export")
    return selected.predicted, reader.score_floor


def _pixel_box(box: Box, width: int, height: int) -> tuple[int, int, int, int]:
    # Pixel rectangles are half-open; do not pad, rescale or expand to a square.
    return (
        math.floor(box.x1 * width), math.floor(box.y1 * height),
        math.ceil(box.x2 * width), math.ceil(box.y2 * height),
    )


def _classify(
    index: int, prediction: ObjectPrediction, frame: np.ndarray,
    extractor: _ImageExtractor, prototypes: ObjectPrototypes, *,
    min_similarity: float, min_margin: float,
) -> dict:
    height, width = frame.shape[:2]
    obj = prediction.object
    box = _pixel_box(obj.box, width, height)
    x1, y1, x2, y2 = box
    row = {
        "index": index,
        "detector": {
            "class_id": obj.class_id, "label": COCO_LABELS[obj.class_id],
            "score": prediction.score,
            "normalized_xyxy": (obj.box.x1, obj.box.y1, obj.box.x2, obj.box.y2),
        },
        "crop_xyxy": box,
        "status": "invalid_crop",
        "label": None, "candidate": None, "similarity": None, "margin": None,
        "reason": "crop_too_small",
        "extract_ns": None, "classify_ns": None,
    }
    if obj.class_id == 0:  # COCO person; this lab processes inanimate objects.
        return {**row, "status": "skipped", "reason": "person_detection"}
    if min(x2 - x1, y2 - y1) < _MIN_EDGE:
        return row
    start = perf_counter_ns()
    try:
        vector = extractor.extract(frame[y1:y2, x1:x2])
    except (InvalidCrop, InsufficientDetail):
        return {**row, "reason": "insufficient_crop_detail", "extract_ns": perf_counter_ns() - start}
    except (ValueError, RuntimeError, cv2.error):
        return {**row, "status": "error", "reason": "extraction_failed",
                "extract_ns": perf_counter_ns() - start}
    row["extract_ns"] = perf_counter_ns() - start
    start = perf_counter_ns()
    try:
        result = recognize(prototypes, vector, min_similarity=min_similarity, min_margin=min_margin)
    except (ValueError, RuntimeError):
        return {**row, "status": "error", "reason": "classification_failed",
                "classify_ns": perf_counter_ns() - start}
    status = "unknown"
    if result.label is not None:
        status = "accepted"
    elif result.reason in ("tie", "low_margin"):
        status = "ambiguous"
    return {**row, **asdict(result), "status": status, "classify_ns": perf_counter_ns() - start}


_COLORS = {
    "accepted": (100, 220, 100),
    "ambiguous": (40, 200, 255),
    "unknown": (255, 215, 0),
    "invalid_crop": (180, 180, 180),
    "skipped": (180, 180, 180),
    "error": (80, 80, 255),
}


def _annotate(frame: np.ndarray, rows: list[dict]) -> np.ndarray:
    # The live preview adds temporal labels; use the same OpenCV drawing
    # primitives with a separate legend so overlapping boxes stay intelligible.
    height, width = frame.shape[:2]
    canvas = np.full((max(height, 42 + 39 * len(rows)), width + 450, 3), 28, np.uint8)
    canvas[:height, :width] = frame
    image = canvas[:height, :width]
    font = cv2.FONT_HERSHEY_SIMPLEX
    title = "Offline DINOv2 | detector + semantic result" if rows else "No detector proposals"
    cv2.putText(canvas, title, (width + 10, 23), font, .48, (255, 255, 255), 1, cv2.LINE_AA)
    for row in rows:
        color = _COLORS[row["status"]]
        x1, y1, x2, y2 = row["crop_xyxy"]
        number = str(row["index"] + 1)
        if x1 < x2 and y1 < y2:
            cv2.rectangle(image, (x1, y1), (x2 - 1, y2 - 1), color, 2, cv2.LINE_AA)
            cv2.putText(image, number, (x1, min(height - 1, y1 + 16)),
                        font, .53, color, 2, cv2.LINE_AA)
        y = 44 + 39 * row["index"]
        candidate = row["label"] or row["candidate"] or "-"
        cv2.putText(canvas, f'{number}. Detector: {row["detector"]["label"]}',
                    (width + 10, y), font, .47, color, 1, cv2.LINE_AA)
        cv2.putText(canvas, f'    DINOv2: {candidate} [{row["status"]}]',
                    (width + 10, y + 17), font, .47, color, 1, cv2.LINE_AA)
    return canvas


def _write_annotation(path: Path, image: np.ndarray) -> None:
    ok, png = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("could not encode annotated PNG")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".sanvic-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(png.tobytes())
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "predictions", "catalog", "weights"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--frame", type=int, default=0)
    parser.add_argument("--annotated", type=Path, help="new PNG file for the annotated image")
    _add_thresholds(parser)
    args = parser.parse_args(argv)
    _check_thresholds(parser, args)
    if args.frame < 0:
        parser.error("--frame must be nonnegative")
    start = perf_counter_ns()
    try:
        _set_opencv()
        predictions = _read_local(args.predictions, _MAX_FILE)
        boxes, score_floor = _read_predictions(predictions, args.session, args.frame)
        image_bytes = _read_local(args.image, _MAX_FILE)
        frame = _decode_image(image_bytes)
        height, width = frame.shape[:2]
        if max(height, width) > _MAX_EDGE or height * width > 16_000_000:
            raise ValueError("image exceeds scene pixel budget")
        snapshot = RecognitionCatalog(args.catalog, extractor="dinov2-small").load()
        load_ns = None
        infer_start = perf_counter_ns()
        rows = []
        if boxes:
            extractor = _catalog_extractor(args.weights, dino=True)
            load_ns = perf_counter_ns() - infer_start
            infer_start = perf_counter_ns()
            rows = [
                _classify(index, box, frame, extractor, snapshot.prototypes,
                          min_similarity=args.min_similarity, min_margin=args.min_margin)
                for index, box in enumerate(boxes)
            ]
        infer_ns = perf_counter_ns() - infer_start
        if args.annotated is not None:
            _write_annotation(args.annotated, _annotate(frame, rows))
    except (OSError, ValueError, RuntimeError, ImportError, cv2.error) as error:
        parser.error(str(error))
    counts = Counter(row["status"] for row in rows)
    print(json.dumps({
        "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
        "predictions_sha256": hashlib.sha256(predictions).hexdigest(),
        "session": args.session, "frame": args.frame, "catalog_revision": snapshot.revision,
        "model": f"{DINOV2_ID}@{DINOV2_REVISION}", "model_sha256": DINOV2_SHA256,
        "width": width, "height": height, "score_floor": score_floor,
        "min_similarity": args.min_similarity, "min_margin": args.min_margin,
        "counts": counts, "detections": rows, "model_load_ns": load_ns,
        "recognition_ns": infer_ns, "wall_ns": perf_counter_ns() - start,
        "peak_rss_bytes": peak_rss_bytes(),
    }, allow_nan=False))
    return int(bool(counts["error"]))


if __name__ == "__main__":
    raise SystemExit(main())
