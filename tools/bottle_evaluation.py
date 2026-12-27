"""Score one already authorized, verified DEV Bottle handoff, without inference."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path

from sanvic.compare_paired_objects import compare_paired_objects
from sanvic.object_dataset import new_output
from sanvic.object_evaluation import ObjectEvaluator
from tools.bottle_handoff import Corpus, Delivery, _pin, _regular, verify


_INPUT_HASHES = (
    "manifest_sha256", "reference_sha256",
    "baseline_prediction_sha256", "candidate_prediction_sha256",
)


def evaluate(corpus: Corpus, *, plan: Path, plan_sha256: str,
             baseline: Delivery, candidate: Delivery, seed: int,
             resamples: int, min_iou: float, score_threshold: float,
             instance_support: bool = False, denominator_support: bool = False) -> dict:
    """Bind the evaluated bytes to the verified handoff, not a received summary.

    Caller must authenticate all external pins, predeclare the scoring settings
    and authorize reading the entire stable private DEV snapshot. The function
    does not establish those facts or provide a live revocation service.
    """
    ObjectEvaluator(min_iou, score_threshold)
    if type(instance_support) is not bool or type(denominator_support) is not bool:
        raise ValueError("Expected boolean support options")
    if (type(seed) is not int or not 0 <= seed < 2**64
            or type(resamples) is not int or not 1 <= resamples <= 10000):
        raise ValueError("Invalid predeclared comparison settings")

    verified = verify(corpus, plan=plan, plan_sha256=plan_sha256,
                      baseline=baseline, candidate=candidate)
    with ExitStack() as stack:
        streams = [
            stack.enter_context(_regular(path))
            for path in (corpus.manifest, corpus.annotations,
                         baseline.predictions, candidate.predictions)
        ]
        quality = compare_paired_objects(
            *streams, partition=corpus.partition, seed=seed, resamples=resamples,
            min_iou=min_iou, score_threshold=score_threshold, class_id=39,
            positive_support=True, instance_support=instance_support,
            denominator_support=denominator_support,
        )
    # Compare digests of the exact streams consumed by the evaluators, after
    # their footers and the stable-file checks. Valid JSON with changed spacing
    # also fails. Never publish a score from a substituted reference or export.
    if any(quality[key] != verified[key] for key in _INPUT_HASHES):
        raise ValueError("Scored streams differ from the verified handoff")

    admissions = quality["admissions"]
    if (quality["partition"] != verified["partition"]
            or quality["class_id"] != verified["class_id"]
            or quality["reference_frames"] != verified["both_present"]
            or admissions["both_present"] != verified["both_present"]
            or any(admissions[key] != 0 for key in (
                "baseline_only", "candidate_only", "neither_present"))
            or len(quality["groups"]) != verified["groups"]):
        raise ValueError("Scored support differs from the verified handoff")

    return {
        "scope": "dev_bottle_verified_export_evaluation",
        "schema_version": 1,
        "evaluation_performed": True,
        "scored_streams_match_handoff": True,
        "parameters": {
            "seed": seed, "resamples": resamples, "min_iou": min_iou,
            "score_threshold": score_threshold, "class_id": 39,
        },
        "handoff": verified,
        "quality": quality,
        "rights_verified": False,
        "human_review_verified": False,
        "native_inference_verified": False,
        "pixel_identity_verified": False,
        "group_independence_verified": False,
        "representativeness_verified": False,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--partition", required=True, choices=("train", "validation"))
    for name in ("manifest", "media-index", "provenance", "annotations", "report",
                 "plan", "plan-pin", "baseline", "baseline-pin", "baseline-receipts",
                 "candidate", "candidate-pin", "candidate-receipts"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resamples", type=int, required=True)
    parser.add_argument("--min-iou", type=float, required=True)
    parser.add_argument("--score-threshold", type=float, required=True)
    parser.add_argument("--denominator-support", action="store_true",
                        help="Report probability of undefined paired group deltas")
    parser.add_argument("--instance-support", action="store_true",
                        help="Diagnose reference gains, losses and matching ambiguity")
    args = parser.parse_args(argv)
    try:
        # Refuse an existing destination before opening any private input.
        if args.report.exists() or args.report.is_symlink():
            raise ValueError("Report already exists")
        corpus = Corpus(args.partition, args.manifest, args.media_index,
                        args.provenance, args.annotations)
        result = evaluate(
            corpus, plan=args.plan, plan_sha256=_pin(args.plan_pin),
            baseline=Delivery(args.baseline, args.baseline_receipts, _pin(args.baseline_pin)),
            candidate=Delivery(args.candidate, args.candidate_receipts, _pin(args.candidate_pin)),
            seed=args.seed, resamples=args.resamples, min_iou=args.min_iou,
            score_threshold=args.score_threshold, instance_support=args.instance_support,
                denominator_support=args.denominator_support,
        )
        with new_output(args.report) as sink:
            json.dump(result, sink, indent=2, allow_nan=False)
            sink.write("\n")
    except (OSError, ValueError, RecursionError, OverflowError):
        parser.exit(1, "Bottle DEV: invalid evaluation or I/O failure; no report published\n")


if __name__ == "__main__":
    main()
