"""Compare exported predictions for one explicitly annotated COCO class only."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryFile
from typing import BinaryIO

from .compare_grouped_objects import compare_grouped_objects
from .corpus_audit import PARTITIONS
from .object_dataset import FrameReader, MAX_LINE_BYTES, new_output


MAX_FRAMES = 100_000
MAX_PROJECTION_BYTES = 128 * 1024**2


def _reference_receipt(reference: BinaryIO, class_id: int) -> dict:
    reference.seek(0)
    reader = FrameReader(reference, "reference")
    boxes = 0
    for frame in reader:
        if reader.records > MAX_FRAMES:
            raise ValueError("Reference frame budget exceeded")
        if any(obj.class_id != class_id for obj in frame.reference):
            raise ValueError("Reference must contain only the selected class")
        boxes += len(frame.reference)
    return {"sha256": reader.sha256, "frames": reader.records, "boxes": boxes}


def _project(source: BinaryIO, sink: BinaryIO, class_id: int) -> dict:
    source.seek(0)
    reader = FrameReader(source, "predictions")
    written = 0

    def write(row: dict) -> None:
        nonlocal written
        data = (json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n").encode()
        if len(data) > MAX_LINE_BYTES or len(data) > MAX_PROJECTION_BYTES - written:
            raise ValueError("Projection byte budget exceeded")
        sink.write(data)
        written += len(data)

    write({
        "kind": "manifest", "schema_version": 1, "role": "predictions",
        "score_floor": reader.score_floor,
        "metadata": {"projection_class_id": class_id},
    })
    raw_empty = projected_empty = ignored = retained = 0
    for frame in reader:
        if reader.records > MAX_FRAMES:
            raise ValueError("Prediction frame budget exceeded")
        objects = []
        for prediction in frame.predicted:
            obj = prediction.object
            if obj.class_id != class_id:
                ignored += 1
                continue
            box = obj.box
            objects.append({
                "class_id": class_id, "score": prediction.score,
                "box": [box.x1, box.y1, box.x2, box.y2],
            })
        raw_empty += not frame.predicted
        projected_empty += not objects
        retained += len(objects)
        write({
            "kind": "frame", "session_id": frame.session_id,
            "frame_index": frame.frame_index, "objects": objects,
        })
    write({"kind": "end", "records": reader.records})
    sink.seek(0)
    return {
        "source_sha256": reader.sha256,
        "score_floor": reader.score_floor,
        "frames": reader.records,
        "raw_explicit_empty": raw_empty,
        "class_explicit_empty": projected_empty,
        "ignored_other_class_objects": ignored,
        "retained_target_objects": retained,
        "projected_bytes": written,
    }


def compare_class_projection(
    manifest: BinaryIO, reference: BinaryIO, baseline: BinaryIO, candidate: BinaryIO,
    *, class_id: int, partition: str, seed: int, resamples: int,
    min_iou: float = 0.5, score_threshold: float = 0.4,
) -> dict:
    """Compare only one class, on caller-declared complete class references.

    An empty reference is a declared negative for this class, not all classes.
    Unknown frames must not be encoded as empty references. All source
    prediction objects validate before filtering; row keys and score floors
    are preserved. No rights, annotation correctness or independence proof.
    """
    if type(class_id) is not int or not 0 <= class_id < 80:
        raise ValueError("Expected a COCO class ID from 0 to 79")
    receipt = _reference_receipt(reference, class_id)
    with TemporaryFile(mode="w+b") as left, TemporaryFile(mode="w+b") as right:
        left_receipt = _project(baseline, left, class_id)
        right_receipt = _project(candidate, right, class_id)
        result = compare_grouped_objects(
            manifest, reference, left, right, partition=partition, seed=seed,
            resamples=resamples, min_iou=min_iou, score_threshold=score_threshold,
        )
    admissions = result["admissions"]
    if (admissions["reference_sha256"] != receipt["sha256"]
            or admissions["reference_frames"] != receipt["frames"]):
        raise ValueError("Reference changed between projection and comparison")
    for key, source in (("baseline", left_receipt), ("candidate", right_receipt)):
        if (admissions[f"{key}_present"] != source["frames"]
                or admissions[f"{key}_explicit_empty"] != source["class_explicit_empty"]
                or admissions[f"{key}_score_floor"] != source["score_floor"]):
            raise ValueError("Projected admission receipt mismatch")
    stats = result["statistics"]
    for key in ("baseline", "candidate"):
        counts = stats[key]
        if counts["true_positives"] + counts["false_negatives"] != receipt["boxes"]:
            raise ValueError("Target reference support disagrees with comparison")
    return {
        "schema_version": 1,
        "scope": "single_class_projection_of_exported_predictions",
        "class_id": class_id,
        "reference_coverage": "caller_declared_for_selected_class_only",
        "source_reference": receipt,
        "source_predictions": {"baseline": left_receipt, "candidate": right_receipt},
        "projected_comparison": result,
        "all_class_evaluation": False,
        "human_review_verified": False,
        "rights_verified": False,
        "representativeness_verified": False,
        "native_inference_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "annotations", "baseline", "candidate", "report"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--class-id", type=int, required=True)
    parser.add_argument("--partition", choices=PARTITIONS, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resamples", type=int, required=True)
    parser.add_argument("--min-iou", type=float, default=0.5)
    parser.add_argument("--score-threshold", type=float, default=0.4)
    args = parser.parse_args()
    try:
        with (args.manifest.open("rb") as manifest, args.annotations.open("rb") as reference,
              args.baseline.open("rb") as baseline, args.candidate.open("rb") as candidate):
            result = compare_class_projection(
                manifest, reference, baseline, candidate, class_id=args.class_id,
                partition=args.partition, seed=args.seed, resamples=args.resamples,
                min_iou=args.min_iou, score_threshold=args.score_threshold,
            )
        with new_output(args.report) as report:
            json.dump(result, report, indent=2, allow_nan=False)
            report.write("\n")
    except (ValueError, OSError):
        parser.exit(1, "Class projection: invalid input or I/O failure; no report published\n")


if __name__ == "__main__":
    main()
