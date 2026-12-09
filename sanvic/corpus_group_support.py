"""Count declared group support, distinguishing unknowns from negatives."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import BinaryIO, TypedDict

from .corpus_audit import PARTITIONS, CorpusSession, _audit_corpus
from .object_dataset import new_output


class _GroupTotals(TypedDict):
    groups: int
    per_class: dict[str, dict[str, int]]


class GroupSupport:
    """One bit mask and completeness flag per declared group, no frame history."""

    def __init__(self, target_classes: tuple[int, ...]) -> None:
        if (type(target_classes) is not tuple or not 1 <= len(target_classes) <= 80
                or any(type(c) is not int or not 0 <= c < 80 for c in target_classes)
                or len(set(target_classes)) != len(target_classes)):
            raise ValueError("Invalid target classes")
        self.targets = tuple(sorted(target_classes))
        self.groups: dict[str, tuple[str, bool, int]] = {}

    def observe(self, session: CorpusSession, complete: bool, classes: set[int]) -> None:
        # Called only by the strict audit after checking ordering and partition.
        _, prior_complete, mask = self.groups.get(session.group_id, (session.partition, True, 0))
        for class_id in classes:
            mask |= 1 << class_id
        self.groups[session.group_id] = (session.partition, prior_complete and complete, mask)

    def summary(self) -> dict:
        keys = ("complete_positive_groups", "complete_negative_groups",
                "incomplete_positive_groups", "unknown_groups")
        totals: dict[str, _GroupTotals] = {part: {"groups": 0, "per_class": {
            str(c): dict.fromkeys(keys, 0) for c in self.targets
        }} for part in PARTITIONS}
        for part, complete, mask in self.groups.values():
            totals[part]["groups"] += 1
            for c in self.targets:
                positive = bool(mask & (1 << c))
                index = (0 if positive else 1) if complete else (2 if positive else 3)
                totals[part]["per_class"][str(c)][keys[index]] += 1
        return totals


def audit_group_support(manifest: BinaryIO, annotations: BinaryIO,
                        target_classes: tuple[int, ...]) -> dict:
    support = GroupSupport(target_classes)
    audit = _audit_corpus(manifest, annotations, on_session=support.observe)
    return {
        "schema_version": 1,
        "kind": "corpus_group_support",
        "target_classes": support.targets,
        "manifest_sha256": audit["manifest_sha256"],
        "annotation_sha256": audit["annotation_sha256"],
        "group_independence_verified": False,
        "partitions": support.summary(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--class-id", type=int, action="append", required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        with ExitStack() as stack:
            output = stack.enter_context(new_output(args.report)) if args.report else None
            manifest = stack.enter_context(args.manifest.open("rb"))
            annotations = stack.enter_context(args.annotations.open("rb"))
            result = audit_group_support(manifest, annotations, tuple(args.class_id))
            report = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
            if output is not None:
                output.write(report)
        print(report, end="")
    except (ValueError, OSError):
        parser.exit(1, "Group support: invalid input or I/O failure; no assessment published\n")


if __name__ == "__main__":
    main()
