"""Strict streaming alignment of normalized object annotation/prediction files."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import BinaryIO, TextIO

from .object_dataset import FrameReader, _write_json, new_output
from .object_evaluation import ObjectEvaluator


def evaluate_streams(
    reference: BinaryIO,
    predicted: BinaryIO,
    *,
    min_iou: float = 0.5,
    score_threshold: float = 0.4,
    num_classes: int = 80,
    max_boxes_per_frame: int = 500,
    session_report: TextIO | None = None,
    partition: str | None = None,
) -> dict:
    """Missing predictions are empty; predictions without an annotation are errors.

    Only complete, validated streams yield a result. Retain one row per input
    and evaluator counts; never collect a session/frame history in memory.
    Optional session rows are provisional until this function succeeds and writes
    an end record. Use new_output for a file sink to publish only on success.
    The partition is a caller-declared label, not a check for dataset leakage.
    """
    if (session_report is None and partition is not None) or (
        session_report is not None and partition not in ("train", "validation", "test")
    ):
        raise ValueError(
            "A session report requires an explicit train/validation/test partition"
        )

    def new_evaluator() -> ObjectEvaluator:
        return ObjectEvaluator(
            min_iou, score_threshold, num_classes, max_boxes_per_frame
        )

    evaluator = new_evaluator()
    refs = FrameReader(
        reference, "reference", num_classes=num_classes, max_boxes=max_boxes_per_frame
    )
    preds = FrameReader(
        predicted, "predictions", num_classes=num_classes, max_boxes=max_boxes_per_frame
    )
    score_floor = preds.score_floor
    if score_floor is None or score_threshold < score_floor:
        raise ValueError("Evaluation threshold is below the export score floor")
    if session_report is not None:
        _write_json(
            session_report,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "session_object_evaluation",
                "partition": partition,
                "evaluation_scope": "all_annotated_frames",
                "min_iou": min_iou,
                "score_threshold": score_threshold,
                "num_classes": num_classes,
                "max_boxes_per_frame": max_boxes_per_frame,
            },
        )
    prediction = next(preds, None)
    aligned = missing = sessions = 0
    session_aligned = session_missing = 0
    last_session = None
    current = evaluator

    def finish_session() -> None:
        if session_report is not None:
            evaluator.merge(current)
            _write_json(
                session_report,
                {
                    "kind": "session",
                    "session_id": last_session,
                    **current.summary(),
                    "aligned_prediction_frames": session_aligned,
                    "missing_prediction_frames": session_missing,
                },
            )

    for actual in refs:
        if actual.session_id != last_session:
            if last_session is not None:
                finish_session()
            current = new_evaluator() if session_report is not None else evaluator
            session_aligned = session_missing = 0
            sessions += 1
            last_session = actual.session_id
        if prediction is not None and prediction.key < actual.key:
            raise ValueError("Prediction frame has no corresponding annotation")
        if prediction is not None and prediction.key == actual.key:
            current.update(actual.reference, prediction.predicted)
            aligned += 1
            session_aligned += 1
            prediction = next(preds, None)
        else:
            current.update(actual.reference, ())
            missing += 1
            session_missing += 1
    if prediction is not None:
        raise ValueError("Prediction frame has no corresponding annotation")
    if last_session is not None:
        finish_session()
    result = {
        **evaluator.summary(),
        "evaluation_scope": "all_annotated_frames",
        "sessions_evaluated": sessions,
        "aligned_prediction_frames": aligned,
        "missing_prediction_frames": missing,
        "reference_sha256": refs.sha256,
        "prediction_sha256": preds.sha256,
        "prediction_score_floor": score_floor,
    }
    if session_report is not None:
        _write_json(
            session_report, {"kind": "end", "sessions": sessions, "summary": result}
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--min-iou", type=float, default=0.5)
    parser.add_argument("--score-threshold", type=float, default=0.4)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--sessions-report", type=Path)
    parser.add_argument("--partition", choices=("train", "validation", "test"))
    args = parser.parse_args()
    try:
        outputs = [p for p in (args.report, args.sessions_report) if p is not None]
        if any(path.exists() or path.is_symlink() for path in outputs):
            raise FileExistsError("Report already exists; choose a new output file")
        if len({path.resolve() for path in outputs}) != len(outputs):
            raise ValueError("Choose distinct report output files")
        with ExitStack() as stack:
            refs = stack.enter_context(args.annotations.open("rb"))
            preds = stack.enter_context(args.predictions.open("rb"))
            sessions = (
                stack.enter_context(new_output(args.sessions_report))
                if args.sessions_report is not None
                else None
            )
            result = evaluate_streams(
                refs,
                preds,
                min_iou=args.min_iou,
                score_threshold=args.score_threshold,
                session_report=sessions,
                partition=args.partition,
            )
            output = json.dumps(result, indent=2, allow_nan=False) + "\n"
            if args.report:
                handle = stack.enter_context(new_output(args.report))
                handle.write(output)
        print(output, end="")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Object evaluation: {exc}\n")


if __name__ == "__main__":
    main()
