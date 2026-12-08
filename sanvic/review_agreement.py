"""Compare two human reference streams without treating missing reviews as negatives."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import BinaryIO, TextIO

from .corpus_audit import CorpusManifest
from .object_dataset import FrameReader, FrameRecord, _write_json, new_output
from .object_evaluation import ObjectEvaluator, ObjectPrediction


def _neutral(counts: dict) -> dict:
    return {
        "matched_boxes": counts["true_positives"],
        "unmatched_a": counts["false_negatives"],
        "unmatched_b": counts["false_positives"],
    }


def compare_reviews(
    manifest: BinaryIO, review_a: BinaryIO, review_b: BinaryIO, *,
    min_iou: float, report: TextIO | None = None,
) -> dict:
    """Compare common reviewed frames; a missing row is not a negative label.

    Keys are checked against the declared manifest, not decoded media. The
    caller must establish alignment, independence and a common class mapping.
    Optional report rows are provisional until the validated footer is written.
    """
    if type(min_iou) not in (int, float) or not 0 < min_iou <= 1:
        raise ValueError("Invalid review IoU threshold")
    inventory = CorpusManifest(manifest)
    a, b = FrameReader(review_a, "reference"), FrameReader(review_b, "reference")
    left, right = next(a, None), next(b, None)
    totals = dict.fromkeys(("declared_frames", "reviewed_both", "reviewed_a_only",
                            "reviewed_b_only", "reviewed_neither", "both_empty",
                            "all_boxes_matched_frames", "box_disagreement_frames"), 0)
    aggregate = ObjectEvaluator(min_iou=min_iou, score_threshold=1)
    if report is not None:
        _write_json(report, {"kind": "manifest", "schema_version": 1,
                             "role": "annotation_review_comparison", "min_iou": min_iou})

    def flag(frame: FrameRecord, status: str, **details: object) -> None:
        if report is not None:
            _write_json(report, {"kind": "disagreement", "session_id": frame.session_id,
                                 "frame_index": frame.frame_index, "status": status, **details})

    for session in inventory.sessions():
        totals["declared_frames"] += session.frame_count
        for frame in (left, right):
            if frame is not None and frame.session_id < session.session_id:
                raise ValueError("Review session absent from corpus manifest")
        while True:
            l = left if left is not None and left.session_id == session.session_id else None
            r = right if right is not None and right.session_id == session.session_id else None
            if l is None and r is None:
                break
            for frame in (l, r):
                if frame is not None and frame.frame_index >= session.frame_count:
                    raise ValueError("Review index exceeds declared frame count")
            if l is not None and (r is None or l.key < r.key):
                totals["reviewed_a_only"] += 1
                flag(l, "review_b_missing", boxes_a=len(l.reference))
                left = next(a, None)
            elif r is not None and (l is None or r.key < l.key):
                totals["reviewed_b_only"] += 1
                flag(r, "review_a_missing", boxes_b=len(r.reference))
                right = next(b, None)
            else:
                # The two one-sided cases and the empty pair are excluded.
                assert l is not None and r is not None
                totals["reviewed_both"] += 1
                if not l.reference and not r.reference:
                    # Explicitly empty on both sides: no class can disagree.
                    # Preserve the aggregate's frame count without a temporary
                    # evaluator, per-frame summary or merge.
                    totals["both_empty"] += 1
                    aggregate.update((), ())
                    totals["all_boxes_matched_frames"] += 1
                else:
                    current = ObjectEvaluator(min_iou=min_iou, score_threshold=1)
                    current.update(l.reference, tuple(ObjectPrediction(obj, 1.) for obj in r.reference))
                    result = current.summary()
                    counts = _neutral(result["micro"])
                    aggregate.merge(current)
                    if counts["unmatched_a"] or counts["unmatched_b"]:
                        totals["box_disagreement_frames"] += 1
                        flag(l, "box_disagreement", **counts,
                             per_class={key: _neutral(value) for key, value in result["per_class"].items()})
                    else:
                        totals["all_boxes_matched_frames"] += 1
                left, right = next(a, None), next(b, None)
    if left is not None or right is not None:
        raise ValueError("Review session absent from corpus manifest")
    totals["reviewed_neither"] = totals["declared_frames"] - sum(
        totals[key] for key in ("reviewed_both", "reviewed_a_only", "reviewed_b_only")
    )
    result = aggregate.summary()
    summary = {
        "schema_version": 1, "min_iou": min_iou, **totals,
        "matching": result["matching"], "boxes": _neutral(result["micro"]),
        "per_class": {key: _neutral(value) for key, value in result["per_class"].items()},
        "manifest_sha256": inventory.sha256, "review_a_sha256": a.sha256,
        "review_b_sha256": b.sha256, "identical_inputs": a.sha256 == b.sha256,
        "media_alignment_verified": False, "independent_review_verified": False,
    }
    if report is not None:
        _write_json(report, {"kind": "end", "summary": summary})
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--review-a", type=Path, required=True)
    parser.add_argument("--review-b", type=Path, required=True)
    parser.add_argument("--min-iou", type=float, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        with ExitStack() as stack:
            manifest = stack.enter_context(args.manifest.open("rb"))
            a = stack.enter_context(args.review_a.open("rb"))
            b = stack.enter_context(args.review_b.open("rb"))
            report = stack.enter_context(new_output(args.report)) if args.report else None
            result = compare_reviews(manifest, a, b, min_iou=args.min_iou, report=report)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError):
        parser.exit(1, "Review comparison: invalid input or I/O failure; no completed report\n")


if __name__ == "__main__":
    main()
