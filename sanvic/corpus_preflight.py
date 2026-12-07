"""Check explicit structural corpus minima; never certify data authorization."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import BinaryIO

from .corpus_audit import MAX_SESSIONS, PARTITIONS, audit_corpus
from .object_dataset import new_output


@dataclass(frozen=True, slots=True)
class CorpusRequirements:
    """Exploratory minima, fixed before inference; no statistical guarantees.

    Positive support is measured in sessions, not independent groups. A manual
    review must establish the provenance and dependence of those sessions.
    """

    target_classes: tuple[int, ...]
    partitions: tuple[str, ...] = ("validation", "test")
    min_groups: int = 2
    min_positive_sessions: int = 2
    min_negative_sessions: int = 1

    def __post_init__(self) -> None:
        if (
            type(self.target_classes) is not tuple
            or not self.target_classes
            or len(self.target_classes) > 80
            or any(type(c) is not int or not 0 <= c < 80 for c in self.target_classes)
            or len(set(self.target_classes)) != len(self.target_classes)
            or type(self.partitions) is not tuple
            or not self.partitions
            or any(type(p) is not str or p not in PARTITIONS for p in self.partitions)
            or len(set(self.partitions)) != len(self.partitions)
        ):
            raise ValueError("Invalid target classes or required partitions")
        for value in (
            self.min_groups, self.min_positive_sessions, self.min_negative_sessions
        ):
            if type(value) is not int or not 1 <= value <= MAX_SESSIONS:
                raise ValueError("Corpus minima must be integers in [1,10000]")


def check_corpus(
    manifest: BinaryIO, annotations: BinaryIO, requirements: CorpusRequirements
) -> dict:
    """Audit complete streams before checking minima; never retain frame history.

    The audit's streaming parser, inventory cap and publication semantics are
    reused unchanged. A valid but insufficient corpus returns explicit failures;
    malformed data raises instead of returning a partial assessment.
    """
    if not isinstance(requirements, CorpusRequirements):
        raise ValueError("Expected validated corpus requirements")
    audit = audit_corpus(manifest, annotations)
    failures = []

    def require(partition: str, code: str, actual: int, minimum: int, **extra) -> None:
        if actual < minimum:
            failures.append({
                "partition": partition, "code": code,
                "actual": actual, "minimum": minimum, **extra,
            })

    for part in requirements.partitions:
        totals = audit["partitions"][part]
        require(part, "groups_below_minimum", totals["groups"], requirements.min_groups)
        require(
            part, "negative_sessions_below_minimum",
            totals["negative_sessions"], requirements.min_negative_sessions,
        )
        # A nonempty partition with all declared frames explicitly labelled is
        # required. Missing labels cannot be interpreted as negative evidence.
        require(part, "sessions_missing", totals["sessions"], 1)
        if totals["missing_annotation_frames"]:
            failures.append({
                "partition": part, "code": "annotations_incomplete",
                "missing_frames": totals["missing_annotation_frames"],
            })
        for class_id in sorted(requirements.target_classes):
            support = totals["per_class"].get(str(class_id), {})
            require(
                part, "positive_sessions_below_minimum", support.get("sessions", 0),
                requirements.min_positive_sessions, class_id=class_id,
            )
    return {
        "schema_version": 1,
        "check": "corpus_structural_minima_v1",
        "structural_requirements_met": not failures,
        "requirements": asdict(requirements),
        "failures": failures,
        "manual_review_required": [
            "provenance_and_rights", "media_bytes_and_decode_alignment",
            "group_independence_and_class_support_by_group",
            "annotation_quality_and_target_class_negatives",
            "representativeness_and_statistical_power", "held_out_test_access",
        ],
        "audit": audit,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--class-id", type=int, action="append", required=True)
    parser.add_argument("--partition", choices=PARTITIONS, action="append")
    parser.add_argument("--min-groups", type=int, default=2)
    parser.add_argument("--min-positive-sessions", type=int, default=2)
    parser.add_argument("--min-negative-sessions", type=int, default=1)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        requirements = CorpusRequirements(
            tuple(args.class_id), tuple(args.partition or ("validation", "test")),
            args.min_groups, args.min_positive_sessions, args.min_negative_sessions,
        )
        with ExitStack() as stack:
            report = stack.enter_context(new_output(args.report)) if args.report else None
            manifest = stack.enter_context(args.manifest.open("rb"))
            labels = stack.enter_context(args.annotations.open("rb"))
            result = check_corpus(manifest, labels, requirements)
            text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
            if report is not None:
                report.write(text)
        print(text, end="")
    except (ValueError, OSError):
        # Do not expose local input paths or a raw annotation in diagnostic text.
        parser.exit(1, "Corpus preflight: invalid input or I/O failure; no assessment published\n")
    if not result["structural_requirements_met"]:
        parser.exit(2, "Corpus preflight: structural minima unmet; see assessment\n")


if __name__ == "__main__":
    main()
