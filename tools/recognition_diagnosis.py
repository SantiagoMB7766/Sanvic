"""Diagnose one target class offline from full detector exports and reviewed boxes."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import BinaryIO

from sanvic.detection import COCO_LABELS
from sanvic.object_dataset import FrameReader
from sanvic.object_evaluation import box_iou


def diagnose(
    reference: BinaryIO, predictions: BinaryIO, *,
    class_id: int, min_iou: float, score_threshold: float,
) -> dict:
    if not 0 <= class_id < len(COCO_LABELS) or not 0 < min_iou <= 1:
        raise ValueError("invalid target class or IoU threshold")

    refs = FrameReader(reference, "reference", num_classes=len(COCO_LABELS))
    preds = FrameReader(predictions, "predictions", num_classes=len(COCO_LABELS))
    if preds.score_floor is None or not preds.score_floor <= score_threshold <= 1:
        raise ValueError("threshold must be between the export score floor and 1")
    prediction = next(preds, None)
    positives: Counter[str] = Counter()
    negatives: Counter[str] = Counter()
    confusion: Counter[int] = Counter()
    unreviewed_predictions = false_positive_boxes = other_correct_boxes = 0

    for row in refs:
        targets = row.reference
        if len(targets) > 1 or any(target.class_id != class_id for target in targets):
            raise ValueError("reference rows must contain zero or one box of the target class")
        counts = positives if targets else negatives
        while prediction is not None and prediction.key < row.key:
            unreviewed_predictions += 1
            prediction = next(preds, None)
        if prediction is None or prediction.key != row.key:
            counts["omitted"] += 1
            continue

        candidates = [p for p in prediction.predicted if p.score >= score_threshold]
        prediction = next(preds, None)
        if not targets:
            false_positives = sum(p.object.class_id == class_id for p in candidates)
            false_positive_boxes += false_positives
            counts["false_positive" if false_positives else "no_target_prediction"] += 1
            continue
        if not candidates:
            counts["no_detection"] += 1
            continue

        overlaps = [(box_iou(targets[0].box, p.object.box), p) for p in candidates]
        iou, best = max(overlaps, key=lambda match: (match[0], match[1].score))
        if iou == 0:
            counts["no_overlap"] += 1
        elif iou < min_iou:
            counts["poor_localization"] += 1
        elif best.object.class_id == class_id:
            counts["correct"] += 1
        else:
            counts["wrong_class"] += 1
            confusion[best.object.class_id] += 1
            other_correct_boxes += any(
                overlap >= min_iou and p.object.class_id == class_id for overlap, p in overlaps
            )

    while prediction is not None:
        unreviewed_predictions += 1
        prediction = next(preds, None)
    return {
        "target": {"class_id": class_id, "label": COCO_LABELS[class_id]},
        "min_iou": min_iou,
        "score_threshold": score_threshold,
        "export_score_floor": preds.score_floor,
        "reference_frames": refs.records,
        "prediction_frames": preds.records,
        "unreviewed_prediction_frames": unreviewed_predictions,
        "positive_frames": sum(positives.values()),
        "positive_outcomes": dict(positives),
        "negative_frames": sum(negatives.values()),
        "negative_outcomes": dict(negatives),
        "negative_false_positive_boxes": false_positive_boxes,
        "correct_class_also_localized": other_correct_boxes,
        "confusions": [
            {"class_id": other, "label": COCO_LABELS[other], "count": count}
            for other, count in sorted(confusion.items())
        ],
        "reference_sha256": refs.sha256,
        "prediction_sha256": preds.sha256,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--class-id", type=int, required=True)
    parser.add_argument("--min-iou", type=float, required=True)
    parser.add_argument("--score-threshold", type=float, required=True)
    args = parser.parse_args(argv)
    try:
        with args.annotations.open("rb") as refs, args.predictions.open("rb") as preds:
            report = diagnose(refs, preds, class_id=args.class_id, min_iou=args.min_iou,
                              score_threshold=args.score_threshold)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
