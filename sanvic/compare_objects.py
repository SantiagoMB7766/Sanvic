"""Compare complete object session reports on one declared corpus/partition."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import BinaryIO, TextIO

from .object_dataset import _write_json, new_output
from .object_evaluation import Counts
from .session_reports import SessionReportReader, _counts, _COVERAGE


def _difference(base: Counts, candidate: Counts) -> dict:
    a, b = base.as_dict(), candidate.as_dict()
    return {
        key: None if a[key] is None or b[key] is None else b[key] - a[key] for key in a
    }


def _compare_rows(base: dict, candidate: dict) -> dict:
    if base["frames_evaluated"] != candidate["frames_evaluated"]:
        raise ValueError("Compared reports have different annotated frame counts")
    per_class = {}
    for key in sorted(
        base["per_class"].keys() | candidate["per_class"].keys(), key=int
    ):
        a = _counts(base["per_class"][key]) if key in base["per_class"] else Counts()
        b = (
            _counts(candidate["per_class"][key])
            if key in candidate["per_class"]
            else Counts()
        )
        if a.true_positives + a.false_negatives != b.true_positives + b.false_negatives:
            raise ValueError("Compared reports have different reference class counts")
        per_class[key] = _difference(a, b)
    return {
        "baseline": {
            "micro": _counts(base["micro"]).as_dict(),
            **{k: base[k] for k in _COVERAGE},
        },
        "candidate": {
            "micro": _counts(candidate["micro"]).as_dict(),
            **{k: candidate[k] for k in _COVERAGE},
        },
        "delta": {
            "micro": _difference(_counts(base["micro"]), _counts(candidate["micro"])),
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
        difference = _compare_rows(a, b)
        if session_report is not None:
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
