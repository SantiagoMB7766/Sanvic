"""Compare complete object session reports on one declared corpus/partition."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import BinaryIO, TextIO

from .object_dataset import _write_json, new_output
from .object_evaluation import Counts
from .session_reports import SessionReportReader, _COVERAGE


def _difference(base: Counts, candidate: Counts) -> dict:
    a, b = base.as_dict(), candidate.as_dict()
    return {
        key: None if a[key] is None or b[key] is None else b[key] - a[key] for key in a
    }


def _check_reference_support(base: dict, candidate: dict) -> None:
    """Compare support on rows already validated by SessionReportReader."""
    if base["frames_evaluated"] != candidate["frames_evaluated"]:
        raise ValueError("Compared reports have different annotated frame counts")
    left, right = base["per_class"], candidate["per_class"]
    for key in left.keys() | right.keys():
        a, b = left.get(key), right.get(key)
        n_a = a["true_positives"] + a["false_negatives"] if a is not None else 0
        n_b = b["true_positives"] + b["false_negatives"] if b is not None else 0
        if n_a != n_b:
            raise ValueError("Compared reports have different reference class counts")


def _validated_counts(metrics: dict) -> Counts:
    """Use counts from an already validated report row, not its stored ratios."""
    return Counts(metrics["true_positives"], metrics["false_positives"],
                  metrics["false_negatives"])


def _compare_rows(base: dict, candidate: dict) -> dict:
    _check_reference_support(base, candidate)
    left, right = base["per_class"], candidate["per_class"]
    per_class = {}
    for key in sorted(left.keys() | right.keys(), key=int):
        a = _validated_counts(left[key]) if key in left else Counts()
        b = _validated_counts(right[key]) if key in right else Counts()
        per_class[key] = _difference(a, b)
    a, b = _validated_counts(base["micro"]), _validated_counts(candidate["micro"])
    return {
        "baseline": {"micro": a.as_dict(), **{k: base[k] for k in _COVERAGE}},
        "candidate": {"micro": b.as_dict(), **{k: candidate[k] for k in _COVERAGE}},
        "delta": {
            "micro": _difference(a, b),
            **{k: candidate[k] - base[k] for k in _COVERAGE},
        },
        "per_class_delta": per_class,
    }

def compare_reports(
    baseline: BinaryIO, candidate: BinaryIO, *, session_report: TextIO | None = None
) -> dict:
    """Return only after both reports validate; optional sink rows are provisional.

    Use new_output for a file sink. Fingerprints check declared identity and
    reproducibility, not annotation quality, authorship or statistical validity.
    """
    base, other = SessionReportReader(baseline), SessionReportReader(candidate)
    if base.manifest != other.manifest:
        raise ValueError(
            "Reports require identical partition, scope and evaluation parameters"
        )
    if session_report is not None:
        _write_json(
            session_report,
            {
                **base.manifest,
                "role": "session_object_comparison",
                "direction": "candidate_minus_baseline",
            },
        )
    while True:
        a, b = next(base, None), next(other, None)
        if a is None and b is None:
            break
        if a is None or b is None or a["session_id"] != b["session_id"]:
            raise ValueError("Compared reports must contain identical ordered sessions")
        if session_report is None:
            _check_reference_support(a, b)
        else:
            difference = _compare_rows(a, b)
            _write_json(
                session_report,
                {"kind": "session", "session_id": a["session_id"], **difference},
            )
    a, b = base.summary, other.summary
    if a["reference_sha256"] != b["reference_sha256"]:
        raise ValueError("Compared reports have different annotation fingerprints")
    result = {
        "schema_version": 1,
        "direction": "candidate_minus_baseline",
        "partition": base.manifest["partition"],
        "evaluation_scope": base.manifest["evaluation_scope"],
        "matching": a["matching"],
        "evaluation_parameters": {
            k: base.manifest[k]
            for k in (
                "min_iou",
                "score_threshold",
                "num_classes",
                "max_boxes_per_frame",
            )
        },
        "sessions_compared": base.sessions,
        "reference_sha256": a["reference_sha256"],
        "baseline_report_sha256": base.sha256,
        "candidate_report_sha256": other.sha256,
        "baseline_prediction_sha256": a["prediction_sha256"],
        "candidate_prediction_sha256": b["prediction_sha256"],
        "baseline_score_floor": a["prediction_score_floor"],
        "candidate_score_floor": b["prediction_score_floor"],
        **_compare_rows(a, b),
    }
    if session_report is not None:
        _write_json(
            session_report,
            {"kind": "end", "sessions": base.sessions, "summary": result},
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--sessions-report", type=Path)
    args = parser.parse_args()
    try:
        paths = [p for p in (args.report, args.sessions_report) if p is not None]
        if any(p.exists() or p.is_symlink() for p in paths):
            raise FileExistsError("Report already exists; choose a new output file")
        if len({p.resolve() for p in paths}) != len(paths):
            raise ValueError("Choose distinct report output files")
        with ExitStack() as stack:
            baseline = stack.enter_context(args.baseline.open("rb"))
            candidate = stack.enter_context(args.candidate.open("rb"))
            sink = (
                stack.enter_context(new_output(args.sessions_report))
                if args.sessions_report
                else None
            )
            result = compare_reports(baseline, candidate, session_report=sink)
            output = json.dumps(result, indent=2, allow_nan=False) + "\n"
            if args.report:
                stack.enter_context(new_output(args.report)).write(output)
        print(output, end="")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Object comparison: {exc}\n")


if __name__ == "__main__":
    main()
