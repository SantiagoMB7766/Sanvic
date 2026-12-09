"""Recompute offline object reports before descriptive paired group comparison."""

import argparse
import json
from pathlib import Path
import platform
from tempfile import TemporaryFile
from typing import BinaryIO

from .compare_admissions import compare_admissions
from .corpus_audit import PARTITIONS, audit_corpus
from .evaluate_objects import evaluate_streams
from .group_comparison_math import compare_group_counts
from .group_reconciliation import reconcile_group_reports
from .object_dataset import new_output


def compare_grouped_objects(
    manifest: BinaryIO, reference: BinaryIO, baseline: BinaryIO, candidate: BinaryIO,
    *, partition: str, seed: int, resamples: int, min_iou: float = 0.5,
    score_threshold: float = 0.4,
) -> dict:
    """Use seekable, stable local inputs; regenerate reports, never trust supplied counts.

    This is descriptive evaluation of exported predictions, not proof of native
    inference, independence, annotation quality, or equal model-only admissions.
    Uses the existing default COCO taxonomy and box budget.
    """
    if partition not in PARTITIONS:
        raise ValueError("Invalid selected partition")
    manifest.seek(0)
    reference.seek(0)
    audit = audit_corpus(manifest, reference)
    selected = audit["partitions"][partition]
    if (not selected["sessions"] or selected["missing_annotation_frames"]
            or any(t["annotated_frames"] for p, t in audit["partitions"].items()
                   if p != partition)):
        raise ValueError("Require complete annotations for exactly one selected partition")
    for stream in (reference, baseline, candidate):
        stream.seek(0)
    admissions = compare_admissions(reference, baseline, candidate)
    if admissions["reference_sha256"] != audit["annotation_sha256"]:
        raise ValueError("Annotation input changed between passes")

    # Session reports are private temporary files, not accumulated in RAM or published.
    with (TemporaryFile(mode="w+t", encoding="utf-8", newline="\n") as left,
          TemporaryFile(mode="w+t", encoding="utf-8", newline="\n") as right):
        summaries = []
        for stream, sink, key in ((baseline, left, "baseline"), (candidate, right, "candidate")):
            reference.seek(0)
            stream.seek(0)
            summary = evaluate_streams(
                reference, stream, min_iou=min_iou, score_threshold=score_threshold,
                session_report=sink, partition=partition,
            )
            if (summary["reference_sha256"] != admissions["reference_sha256"]
                    or summary["prediction_sha256"] != admissions[f"{key}_prediction_sha256"]):
                raise ValueError("Evaluation input changed between passes")
            summaries.append(summary)
        manifest.seek(0)
        reference.seek(0)
        left.seek(0)
        right.seek(0)
        reconciled = reconcile_group_reports(
            manifest, reference, left.buffer, right.buffer, partition=partition,
        )
    if (reconciled.manifest_sha256 != audit["manifest_sha256"]
            or reconciled.reference_sha256 != admissions["reference_sha256"]):
        raise ValueError("Corpus input changed between passes")
    groups = reconciled.groups
    if (sum(g.frames for g in groups.values()),
        sum(g.baseline_aligned for g in groups.values()),
        sum(g.candidate_aligned for g in groups.values())) != (
        admissions["reference_frames"], admissions["baseline_present"],
        admissions["candidate_present"],
    ):
        raise ValueError("Group coverage disagrees with exported admissions")
    statistics = compare_group_counts(
        {key: (g.baseline, g.candidate) for key, g in groups.items()},
        seed=seed, resamples=resamples,
    )
    if (statistics["baseline"] != summaries[0]["micro"]
            or statistics["candidate"] != summaries[1]["micro"]):
        raise ValueError("Grouped counts disagree with recomputed evaluation")
    return {
        "schema_version": 1,
        "scope": "offline_grouped_export_evaluation",
        "partition": partition,
        "python_version": platform.python_version(),
        "manifest_sha256": reconciled.manifest_sha256,
        "baseline_report_sha256": reconciled.baseline_report_sha256,
        "candidate_report_sha256": reconciled.candidate_report_sha256,
        "admissions": admissions,
        "baseline_evaluation": summaries[0],
        "candidate_evaluation": summaries[1],
        "group_coverage": {
            key: {"frames": g.frames, "baseline_missing": g.baseline_missing,
                  "candidate_missing": g.candidate_missing}
            for key, g in sorted(groups.items())
        },
        "statistics": statistics,
        "rights_verified": False,
        "human_review_verified": False,
        "representativeness_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "annotations", "baseline", "candidate", "report"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--partition", choices=PARTITIONS, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resamples", type=int, required=True)
    parser.add_argument("--min-iou", type=float, default=0.5)
    parser.add_argument("--score-threshold", type=float, default=0.4)
    args = parser.parse_args()
    try:
        with (args.manifest.open("rb") as manifest, args.annotations.open("rb") as refs,
              args.baseline.open("rb") as baseline, args.candidate.open("rb") as candidate):
            result = compare_grouped_objects(
                manifest, refs, baseline, candidate, partition=args.partition,
                seed=args.seed, resamples=args.resamples, min_iou=args.min_iou,
                score_threshold=args.score_threshold,
            )
        with new_output(args.report) as report:
            json.dump(result, report, indent=2, allow_nan=False)
            report.write("\n")
    except (ValueError, OSError):
        parser.exit(1, "Grouped comparison: invalid input or I/O failure; no report published\n")


if __name__ == "__main__":
    main()
