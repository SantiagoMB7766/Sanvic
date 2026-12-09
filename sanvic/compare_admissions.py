"""Compare exact exported prediction-frame keys on shared offline references."""

import argparse
import json
from pathlib import Path
from typing import BinaryIO

from .object_dataset import FrameReader, FrameRecord, new_output


def _present(row: FrameRecord | None, key: tuple[str, int]) -> bool:
    if row is not None and row.key < key:
        raise ValueError("Prediction frame has no corresponding annotation")
    return row is not None and row.key == key


def compare_admissions(
    reference: BinaryIO,
    baseline: BinaryIO,
    candidate: BinaryIO,
    *,
    num_classes: int = 80,
    max_boxes: int = 500,
) -> dict:
    """Compare row presence, not native inference, quality or pixel identity.

    An explicitly empty prediction is present. An omitted row is absent.
    All three streams must validate to EOF; no result is returned on failure.
    """
    refs = FrameReader(reference, "reference", num_classes=num_classes, max_boxes=max_boxes)
    left = FrameReader(baseline, "predictions", num_classes=num_classes, max_boxes=max_boxes)
    right = FrameReader(candidate, "predictions", num_classes=num_classes, max_boxes=max_boxes)
    a, b = next(left, None), next(right, None)
    both = baseline_only = candidate_only = neither = 0
    empty_a = empty_b = 0
    for actual in refs:
        has_a, has_b = _present(a, actual.key), _present(b, actual.key)
        if has_a and has_b:
            both += 1
        elif has_a:
            baseline_only += 1
        elif has_b:
            candidate_only += 1
        else:
            neither += 1
        if has_a and a is not None:
            empty_a += not a.predicted
            a = next(left, None)
        if has_b and b is not None:
            empty_b += not b.predicted
            b = next(right, None)
    if a is not None or b is not None:
        raise ValueError("Prediction frame has no corresponding annotation")

    total = refs.records
    identical = baseline_only == candidate_only == 0
    return {
        "schema_version": 1,
        "scope": "exported_prediction_frame_keys_only",
        "reference_sha256": refs.sha256,
        "baseline_prediction_sha256": left.sha256,
        "candidate_prediction_sha256": right.sha256,
        "num_classes": num_classes,
        "max_boxes_per_frame": max_boxes,
        "reference_frames": total,
        "both_present": both,
        "baseline_only": baseline_only,
        "candidate_only": candidate_only,
        "neither_present": neither,
        "baseline_present": both + baseline_only,
        "candidate_present": both + candidate_only,
        "baseline_explicit_empty": empty_a,
        "candidate_explicit_empty": empty_b,
        "baseline_score_floor": left.score_floor,
        "candidate_score_floor": right.score_floor,
        "identical_exported_frame_keys": identical,
        "all_reference_frames_present_in_both": both == total if total else None,
        "nonempty_reference": total > 0,
        "pixel_identity_verified": False,
        "native_inference_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--num-classes", type=int, default=80)
    parser.add_argument("--max-boxes", type=int, default=500)
    args = parser.parse_args()
    try:
        with (
            args.annotations.open("rb") as refs,
            args.baseline.open("rb") as baseline,
            args.candidate.open("rb") as candidate,
        ):
            result = compare_admissions(
                refs, baseline, candidate,
                num_classes=args.num_classes, max_boxes=args.max_boxes,
            )
        with new_output(args.report) as report:
            json.dump(result, report, indent=2, allow_nan=False)
            report.write("\n")
    except (ValueError, OSError):
        parser.exit(1, "Admission comparison: invalid input or I/O failure\n")


if __name__ == "__main__":
    main()
