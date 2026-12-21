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
        return self._summaries(False)[0]

    def development_summary(self) -> tuple[dict, dict]:
        """Return v1 and a separate diagnostic for the same declared groups."""
        return self._summaries(True)

    def _summaries(self, detail: bool) -> tuple[dict, dict]:
        wanted = sum(1 << c for c in self.targets)
        totals: dict[str, _GroupTotals] = {}
        coverage = {}
        for part in PARTITIONS:
            # Count only observed target bits. Absences follow by subtraction.
            complete = incomplete = empty = 0
            positive = [0] * 80
            partial = [0] * 80
            alone = [0] * 80
            for partition, full, mask in self.groups.values():
                if partition != part:
                    continue
                if full:
                    complete += 1
                    if not mask:
                        empty += 1
                        continue
                else:
                    incomplete += 1
                hits = mask & wanted
                counts = positive if full else partial
                while hits:
                    bit = hits & -hits
                    c = bit.bit_length() - 1
                    counts[c] += 1
                    if detail and full and mask == bit:
                        alone[c] += 1
                    hits ^= bit

            per_class = {}
            breakdown = {}
            for c in self.targets:
                negative = complete - positive[c]
                per_class[str(c)] = {
                    "complete_positive_groups": positive[c],
                    "complete_negative_groups": negative,
                    "incomplete_positive_groups": partial[c],
                    "unknown_groups": incomplete - partial[c],
                }
                if detail:
                    strata = {
                        "positive": positive[c],
                        "negative": negative,
                        "target_only": alone[c],
                        "target_with_others": positive[c] - alone[c],
                        "other_classes_only": negative - empty,
                        "empty": empty,
                    }
                    breakdown[str(c)] = {
                        "complete_groups": strata,
                        "minimum_after_one_removal": {
                            name: max(0, count - 1) for name, count in strata.items()
                        } if complete else None,
                    }
            totals[part] = {"groups": complete + incomplete, "per_class": per_class}
            if detail:
                coverage[part] = {"complete": complete, "incomplete": incomplete,
                                  "per_class": breakdown}
        return totals, coverage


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
