"""Strict streaming alignment of normalized object annotation/prediction files."""

import argparse
import json
from pathlib import Path
from typing import BinaryIO

from .object_dataset import FrameReader, new_output
from .object_evaluation import ObjectEvaluator


def evaluate_streams(
    reference: BinaryIO,
    predicted: BinaryIO,
    *,
    min_iou: float = 0.5,
    score_threshold: float = 0.4,
    num_classes: int = 80,
    max_boxes_per_frame: int = 500,
) -> dict:
    """Missing predictions are empty; predictions without an annotation are errors.

    Only complete, validated streams yield a result. Retain one row per input
    and evaluator counts; never collect a session/frame history in memory.
    """
    evaluator = ObjectEvaluator(
        min_iou, score_threshold, num_classes, max_boxes_per_frame
    )
    refs = FrameReader(
        reference, "reference", num_classes=num_classes, max_boxes=max_boxes_per_frame
    )
    preds = FrameReader(
        predicted, "predictions", num_classes=num_classes, max_boxes=max_boxes_per_frame
    )
    if score_threshold < preds.score_floor:
        raise ValueError("Evaluation threshold is below the export score floor")
    prediction = next(preds, None)
    aligned = missing = sessions = 0
    last_session = None
    for actual in refs:
        if actual.session_id != last_session:
            sessions += 1
            last_session = actual.session_id
        if prediction is not None and prediction.key < actual.key:
            raise ValueError("Prediction frame has no corresponding annotation")
        if prediction is not None and prediction.key == actual.key:
            evaluator.update(actual.reference, prediction.predicted)
            aligned += 1
            prediction = next(preds, None)
        else:
            evaluator.update(actual.reference, ())
            missing += 1
    if prediction is not None:
        raise ValueError("Prediction frame has no corresponding annotation")
    return {
        **evaluator.summary(),
        "evaluation_scope": "all_annotated_frames",
        "sessions_evaluated": sessions,
        "aligned_prediction_frames": aligned,
        "missing_prediction_frames": missing,
        "reference_sha256": refs.sha256,
        "prediction_sha256": preds.sha256,
        "prediction_score_floor": preds.score_floor,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--min-iou", type=float, default=0.5)
    parser.add_argument("--score-threshold", type=float, default=0.4)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        if args.report is not None and args.report.exists():
            raise FileExistsError("Report already exists; choose a new output file")
        with args.annotations.open("rb") as refs, args.predictions.open("rb") as preds:
            result = evaluate_streams(
                refs, preds, min_iou=args.min_iou, score_threshold=args.score_threshold
            )
        output = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.report:
            with new_output(args.report) as handle:
                handle.write(output)
        print(output, end="")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Object evaluation: {exc}\n")


if __name__ == "__main__":
    main()
