"""Separate full-agenda quality from quality on common exported frame keys."""

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
import json
from pathlib import Path
import platform
from typing import BinaryIO

from .compare_admissions import _present
from .condition_support import ConditionSupport
from .corpus_audit import CorpusManifest
from .group_comparison_math import _MAX_DRAWS, _MAX_RESAMPLES, compare_group_counts
from .negative_group_support import _summarize as summarize_negatives
from .object_dataset import FrameReader, new_output
from .object_evaluation import Counts, ObjectEvaluator


MAX_FRAMES = 100_000
_STATES = ("both_present", "baseline_only", "candidate_only", "neither_present")
_INSTANCE_STATES = ("forced", "ambiguous", "impossible", "omitted")


@dataclass(slots=True)
class _Group:
    states: Counter = field(default_factory=Counter)
    pairs: dict[bool, tuple[ObjectEvaluator, ObjectEvaluator]] = field(default_factory=dict)
    negatives: Counter = field(default_factory=Counter)
    projection: Counter = field(default_factory=Counter)
    positive_instances: Counter = field(default_factory=Counter)
    instance_transitions: Counter = field(default_factory=Counter)


def _micro(evaluator: ObjectEvaluator) -> Counts:
    counts = evaluator.summary()["micro"]
    return Counts(counts["true_positives"], counts["false_positives"], counts["false_negatives"])


def _positive_summary(instances: Counter, a: Counts, b: Counts) -> dict:
    """Decompose reference support; absent rows are not detector observations."""
    total = sum(instances[state] for state in _STATES)
    result = {
        "reference_instances": total,
        "reference_instances_by_admission": {state: instances[state] for state in _STATES},
    }
    for arm, counts, states in (
        ("baseline", a, ("candidate_only", "neither_present")),
        ("candidate", b, ("baseline_only", "neither_present")),
    ):
        omitted = sum(instances[state] for state in states)
        observed = total - omitted
        observed_fn = counts.false_negatives - omitted
        if observed_fn < 0 or counts.true_positives + observed_fn != observed:
            raise ValueError("Inconsistent positive reference support")
        result[arm] = {
            "omitted_reference_instances": omitted,
            "observed_reference_instances": observed,
            "false_negatives_omitted": omitted,
            "false_negatives_observed": observed_fn,
            "true_positives": counts.true_positives,
            "reference_coverage": observed / total if total else None,
            "recall_observed": counts.true_positives / observed if observed else None,
        }
    return result


def _instance_summary(transitions: Counter) -> dict:
    observed = _INSTANCE_STATES[:-1]
    matrix = {a: {b: transitions[a, b] for b in _INSTANCE_STATES}
              for a in _INSTANCE_STATES}
    return {
        "reference_instances": sum(transitions.values()),
        "transitions": matrix,
        "common_observed_reference_instances": sum(
            matrix[a][b] for a in observed for b in observed
        ),
        "common_observed": {
            "certain_loss_instances": matrix["forced"]["impossible"],
            "possible_loss_instances": sum(
                matrix[a][b] for a in ("forced", "ambiguous")
                for b in ("impossible", "ambiguous")
            ),
            "certain_gain_instances": matrix["impossible"]["forced"],
            "possible_gain_instances": sum(
                matrix[a][b] for a in ("impossible", "ambiguous")
                for b in ("forced", "ambiguous")
            ),
            "ambiguous_reference_instances": sum(
                matrix[a][b] for a in observed for b in observed
                if "ambiguous" in (a, b)
            ),
        },
    }


def _denominator_support(pairs: dict[str, tuple[Counts, Counts]]) -> dict:
    """Describe undefined paired deltas under the existing uniform group bootstrap."""
    n = len(pairs)
    metrics = {}
    if n >= 2:
        for metric in ("precision", "recall", "f1"):
            left = right = both = 0
            for a, b in pairs.values():
                missing_a = getattr(a, metric) is None
                missing_b = getattr(b, metric) is None
                left += missing_a
                right += missing_b
                both += missing_a and missing_b
            # Nonnegative additive denominators vanish iff every draw has
            # zero denominator on that arm. Inclusion-exclusion is over
            # complete ordered samples, not over individual groups.
            metrics[metric] = {
                "baseline_zero_groups": left,
                "candidate_zero_groups": right,
                "both_zero_groups": both,
                "undefined_possible": bool(left or right),
                "undefined_probability_approx": min(1.0, (
                    (left / n) ** n + (right / n) ** n - (both / n) ** n
                )),
            }
    return {"group_count": n, "metrics": metrics}


def compare_paired_objects(
    manifest: BinaryIO, annotations: BinaryIO, baseline: BinaryIO, candidate: BinaryIO,
    *, partition: str, seed: int, resamples: int, min_iou: float = .5,
    score_threshold: float = .4, class_id: int | None = None,
    positive_support: bool = False, instance_support: bool = False,
    denominator_support: bool = False,
    condition_rows: tuple[tuple[int, ...], ...] | None = None,
) -> dict:
    """Compare exhaustive reviewed DEV references on full and common support.

    All four streams start at byte zero, and must validate through their
    footers. Row presence (even empty) does not authenticate native pixels.
    The common subset is diagnostic, not representative by construction.
    With class_id, require a reference restricted to that explicitly reviewed
    class. Validate original prediction rows before projecting them in memory;
    score only the target and accumulate target-negative states in the same pass.
    Optional instance support classifies every reference across all maximum
    matchings in each arm, without attributing identity across frames.
    """
    if (partition not in ("train", "validation")
            or type(seed) is not int or not 0 <= seed < 2**64
            or type(resamples) is not int or not 1 <= resamples <= _MAX_RESAMPLES):
        raise ValueError("Invalid DEV paired comparison profile")
    if any(type(flag) is not bool for flag in (
        positive_support, instance_support, denominator_support
    )):
        raise ValueError("Expected boolean support options")
    if class_id is not None and (type(class_id) is not int or not 0 <= class_id < 80):
        raise ValueError("Expected a COCO class ID from 0 to 79")

    def new_pair() -> tuple[ObjectEvaluator, ObjectEvaluator]:
        return (ObjectEvaluator(min_iou, score_threshold),
                ObjectEvaluator(min_iou, score_threshold))

    # Validate numerical settings before opening any supplied stream.
    overall, common = new_pair(), new_pair()
    inventory = CorpusManifest(manifest)
    sessions = tuple(inventory.sessions())
    if (any(s.partition != partition for s in sessions)
            or len({s.video_sha256 for s in sessions}) != len(sessions)
            or sum(s.frame_count for s in sessions) > MAX_FRAMES
            or len({s.group_id for s in sessions}) * resamples > _MAX_DRAWS):
        raise ValueError("Invalid or oversized single-partition DEV agenda")
    conditions = None
    if condition_rows is not None:
        if (class_id is None or type(condition_rows) is not tuple
                or len(condition_rows) != len(sessions) or len(sessions) > 1000
                or any(s.frame_count != 1 for s in sessions)
                or any(type(row) is not tuple or len(row) > 32
                       or any(type(i) is not int or not 1 <= i <= 32 for i in row)
                       or len(set(row)) != len(row) for row in condition_rows)):
            raise ValueError("Expected bounded single-class still conditions")
        conditions = ConditionSupport(condition_rows)
    refs = FrameReader(annotations, "reference")
    readers = (FrameReader(baseline, "predictions"), FrameReader(candidate, "predictions"))
    if any(r.score_floor is None or r.score_floor > score_threshold for r in readers):
        raise ValueError("Threshold below prediction export floor")
    current = [next(r, None) for r in readers]
    groups: dict[str, _Group] = {}
    for position, session in enumerate(sessions):
        group = groups.setdefault(session.group_id, _Group())
        for index in range(session.frame_count):
            ref = next(refs, None)
            if ref is None or ref.key != (session.session_id, index):
                raise ValueError("Reference does not cover the declared DEV agenda")
            if class_id is not None and any(o.class_id != class_id for o in ref.reference):
                raise ValueError("Reference must contain only the selected class")
            target_negative = class_id is not None and not ref.reference
            negative_states = []
            if target_negative:
                group.negatives["no_boxes"] += 1
            left, right = (_present(row, ref.key) for row in current)
            both = left and right
            state = _STATES[0 if both else 1 if left else 2 if right else 3]
            group.states[state] += 1
            if positive_support:
                group.positive_instances[state] += len(ref.reference)
            if both not in group.pairs:
                group.pairs[both] = new_pair()
            if conditions is not None and not both:
                raise ValueError("Condition diagnostics require complete paired exports")
            pair = group.pairs[both] if conditions is None else new_pair()
            supports = [] if instance_support else None
            for i, (present, arm) in enumerate(zip((left, right), ("baseline", "candidate"))):
                row = current[i]
                if present:
                    assert row is not None
                    group.states[arm + "_explicit_empty"] += not row.predicted
                    predictions = row.predicted
                    if class_id is not None:
                        predictions = tuple(p for p in predictions if p.object.class_id == class_id)
                        group.projection[arm + "_target_empty"] += not predictions
                        group.projection[arm + "_ignored_objects"] += len(row.predicted) - len(predictions)
                        group.projection[arm + "_target_objects"] += len(predictions)
                    if target_negative:
                        alarms = sum(p.score >= score_threshold for p in predictions)
                        group.negatives[arm] += alarms
                        negative_states.append("alarm" if alarms else "clear")
                    if supports is None:
                        pair[i].update(ref.reference, predictions)
                    else:
                        supports.append(pair[i].update_with_support(ref.reference, predictions))
                    current[i] = next(readers[i], None)
                else:
                    if target_negative:
                        negative_states.append("omitted")
                    pair[i].update(ref.reference, ())
                    if supports is not None:
                        supports.append(("omitted",) * len(ref.reference))
            if conditions is not None:
                conditions.add(position, session.group_id, _micro(pair[0]), _micro(pair[1]))
                for target, frame in zip(group.pairs[both], pair, strict=True):
                    target.merge(frame)
            if supports is not None:
                group.instance_transitions.update(zip(*supports, strict=True))
            if target_negative:
                group.negatives[tuple(negative_states)] += 1
    if next(refs, None) is not None or any(row is not None for row in current):
        raise ValueError("Extra reference or prediction outside DEV agenda")

    # Each arm/frame was matched once above. Reuse disjoint counts rather
    # than rerunning matching on the intersection or averaging ratios.
    full_counts, common_counts = {}, {}
    coverage = {}
    totals = Counter()
    positive_totals = Counter()
    positive_by_group = {}
    for key, group in sorted(groups.items()):
        a, b = Counts(), Counts()
        common_support = 0
        for both, pair in group.pairs.items():
            ca, cb = map(_micro, pair)
            a, b = a + ca, b + cb
            for i in range(2):
                overall[i].merge(pair[i])
                if both:
                    common[i].merge(pair[i])
            if both:
                common_counts[key] = (ca, cb)
                common_support = ca.true_positives + ca.false_negatives
        full_counts[key] = (a, b)
        coverage[key] = {
            **{s: group.states[s] for s in _STATES},
            "baseline_explicit_empty": group.states["baseline_explicit_empty"],
            "candidate_explicit_empty": group.states["candidate_explicit_empty"],
            "full_reference_instances": a.true_positives + a.false_negatives,
            "common_reference_instances": common_support,
        }
        totals.update(group.states)
        if positive_support:
            positive_totals.update(group.positive_instances)
            positive_by_group[key] = _positive_summary(group.positive_instances, a, b)

    def evaluation(pair, statistics):
        return {
            "baseline": pair[0].summary(), "candidate": pair[1].summary(),
            "statistics": statistics,
        }

    full_statistics = compare_group_counts(full_counts, seed=seed, resamples=resamples)
    if common_counts == full_counts:
        # Same group IDs, exact integer pairs, seed and replicate count.
        # Keep independent mutable reports, including the nested intervals.
        common_statistics = deepcopy(full_statistics)
    elif common_counts:
        common_statistics = compare_group_counts(common_counts, seed=seed, resamples=resamples)
    else:
        common_statistics = None

    report = {
        "schema_version": 1, "scope": "dev_paired_export_quality",
        "partition": partition, "python_version": platform.python_version(),
        "seed": seed, "resamples": resamples,
        "manifest_sha256": inventory.sha256, "reference_sha256": refs.sha256,
        "baseline_prediction_sha256": readers[0].sha256,
        "candidate_prediction_sha256": readers[1].sha256,
        "baseline_score_floor": readers[0].score_floor,
        "candidate_score_floor": readers[1].score_floor,
        "reference_frames": refs.records,
        "admissions": {s: totals[s] for s in (*_STATES, "baseline_explicit_empty",
                                              "candidate_explicit_empty")},
        "groups": coverage, "full_agenda": evaluation(overall, full_statistics),
        "common_export_keys": evaluation(common, common_statistics),
        "native_inference_verified": False, "pixel_identity_verified": False,
        "target_review_verified": False, "group_independence_verified": False,
        "representativeness_verified": False,
    }
    if denominator_support:
        report["denominator_support"] = {
            "full_agenda": _denominator_support(full_counts),
            "common_export_keys": _denominator_support(common_counts),
        }
    if positive_support:
        report["positive_reference_support"] = {
            "overall": _positive_summary(positive_totals, _micro(overall[0]), _micro(overall[1])),
            "groups": positive_by_group,
            "positive_groups": sum(g["reference_instances"] > 0
                                   for g in positive_by_group.values()),
            "common_positive_groups": sum(
                g["reference_instances_by_admission"]["both_present"] > 0
                for g in positive_by_group.values()
            ),
        }
    if instance_support:
        transitions = Counter()
        by_instance_group = {}
        for key, group in sorted(groups.items()):
            transitions.update(group.instance_transitions)
            by_instance_group[key] = _instance_summary(group.instance_transitions)
        report["instance_support"] = {
            "scope": "per_reference_across_all_maximum_matchings",
            "possible_counts_are_not_jointly_attainable_claims": True,
            "overall": _instance_summary(transitions),
            "groups": by_instance_group,
        }
    if class_id is not None:
        projection = Counter()
        negatives = Counter()
        by_group = {}
        for key, group in sorted(groups.items()):
            projection.update(group.projection)
            negatives.update(group.negatives)
            by_group[key] = summarize_negatives(group.negatives)
        report.update({
            "scope": "dev_paired_single_class_export_quality",
            "class_id": class_id,
            "reference_coverage": "caller_declared_for_selected_class_only",
            "all_class_evaluation": False,
            "source_projection": {
                arm: {"target_explicit_empty": projection[arm + "_target_empty"],
                      "ignored_other_class_objects": projection[arm + "_ignored_objects"],
                      "retained_target_objects": projection[arm + "_target_objects"]}
                for arm in ("baseline", "candidate")
            },
            "target_negative_support": {
                "reference_empty_scope": "selected_class_only",
                "overall": summarize_negatives(negatives), "groups": by_group,
                "negative_groups": sum(g["negative_frames"] > 0 for g in by_group.values()),
                "common_observed_groups": sum(g["common_observed"]["frames"] > 0
                                              for g in by_group.values()),
            },
        })
    if conditions is not None:
        report["condition_support"] = conditions.report()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "annotations", "baseline", "candidate", "report"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--partition", choices=("train", "validation"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resamples", type=int, required=True)
    parser.add_argument("--class-id", type=int, help="Evaluate only this exhaustively reviewed class")
    parser.add_argument("--positive-support", action="store_true",
                        help="Separate omitted and observed false negatives")
    parser.add_argument("--denominator-support", action="store_true",
                        help="Report probability of undefined paired group deltas")
    parser.add_argument("--instance-support", action="store_true",
                        help="Diagnose reference gains, losses and matching ambiguity")
    parser.add_argument("--min-iou", type=float, default=.5)
    parser.add_argument("--score-threshold", type=float, default=.4)
    args = parser.parse_args()
    try:
        with (args.manifest.open("rb") as manifest, args.annotations.open("rb") as refs,
              args.baseline.open("rb") as baseline, args.candidate.open("rb") as candidate):
            result = compare_paired_objects(
                manifest, refs, baseline, candidate, partition=args.partition,
                seed=args.seed, resamples=args.resamples, min_iou=args.min_iou,
                score_threshold=args.score_threshold, class_id=args.class_id,
                positive_support=args.positive_support, instance_support=args.instance_support,
                denominator_support=args.denominator_support,
            )
        with new_output(args.report) as report:
            json.dump(result, report, indent=2, allow_nan=False)
            report.write("\n")
    except (ValueError, OSError):
        parser.exit(1, "Paired comparison: invalid input or I/O failure; no report published\n")


if __name__ == "__main__":
    main()
