"""Strict streaming validation of version-one object evaluation session reports."""

from collections.abc import Iterator
import math
import re
from typing import BinaryIO

from .object_dataset import MAX_LINE_BYTES, _JSONLReader, _number, validate_session
from .object_evaluation import Counts, ObjectEvaluator


_COUNTS = ("true_positives", "false_positives", "false_negatives")
_RATIOS = ("precision", "recall", "f1")
_COVERAGE = (
    "frames_evaluated",
    "aligned_prediction_frames",
    "missing_prediction_frames",
)
_SUMMARY = {
    "schema_version",
    "frames_evaluated",
    "matching",
    "min_iou",
    "score_threshold",
    "micro",
    "per_class",
}
_MATCHING = "maximum_cardinality_per_frame_and_class"
_SCOPE = "all_annotated_frames"
_HASH = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _count(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative integer count")
    return value


def _counts(value: object) -> Counts:
    if not isinstance(value, dict) or set(value) != set(_COUNTS + _RATIOS):
        raise ValueError("Invalid metrics schema")
    counts = Counts(*(_count(value[key]) for key in _COUNTS))
    for key in _RATIOS:
        expected = getattr(counts, key)
        if expected is None:
            if value[key] is not None:
                raise ValueError("Undefined metrics must be null")
        else:
            actual = _number(value[key])
            if not 0 <= actual <= 1 or not math.isclose(
                actual, expected, rel_tol=1e-12, abs_tol=1e-15
            ):
                raise ValueError("Metrics do not agree with counts")
    return counts


class SessionReportReader(_JSONLReader, Iterator[dict]):
    """Keep one row and per-class totals; summary/hash require valid completion.

    Consistency and fingerprints do not authenticate a report's author or labels.
    Never treat yielded rows as a complete evaluation before exhaustion succeeds.
    """

    def __init__(
        self, stream: BinaryIO, *, max_line_bytes: int = MAX_LINE_BYTES
    ) -> None:
        super().__init__(stream, max_line_bytes)
        self._manifest = self._read_json()
        m = self._manifest
        if (
            set(m)
            != {
                "kind",
                "schema_version",
                "role",
                "partition",
                "evaluation_scope",
                "min_iou",
                "score_threshold",
                "num_classes",
                "max_boxes_per_frame",
            }
            or m["kind"] != "manifest"
            or type(m["schema_version"]) is not int
            or m["schema_version"] != 1
            or m["role"] != "session_object_evaluation"
            or m["partition"] not in ("train", "validation", "test")
            or m["evaluation_scope"] != _SCOPE
        ):
            raise ValueError("Invalid session report manifest")
        ObjectEvaluator(
            _number(m["min_iou"]),
            _number(m["score_threshold"]),
            m["num_classes"],
            m["max_boxes_per_frame"],
        )
        self._last_session: str | None = None
        self._totals: dict[str, Counts] = {}
        self._coverage = dict.fromkeys(_COVERAGE, 0)
        self.sessions = 0
        self._complete = self._failed = False
        self._summary: dict | None = None

    @property
    def manifest(self) -> dict:
        """Return a snapshot; validated flat parameters remain owned by the reader."""
        return dict(self._manifest)

    def _validate_summary(self, row: dict, extra: set[str]) -> dict[str, Counts]:
        if (
            set(row) != _SUMMARY | set(_COVERAGE) | extra
            or type(row["schema_version"]) is not int
            or row["schema_version"] != 1
            or row["matching"] != _MATCHING
        ):
            raise ValueError("Invalid session metrics schema or matching protocol")
        for key in ("min_iou", "score_threshold"):
            if _number(row[key]) != self._manifest[key]:
                raise ValueError("Session report parameters disagree")
        frames, aligned, missing = (_count(row[key]) for key in _COVERAGE)
        if frames != aligned + missing:
            raise ValueError("Report frame coverage is inconsistent")
        classes = row["per_class"]
        if not isinstance(classes, dict) or len(classes) > self._manifest["num_classes"]:
            raise ValueError("Invalid class metrics or capacity exceeded")
        result, micro = {}, Counts()
        for key, metrics in classes.items():
            if (
                not key.isascii()
                or not key.isdecimal()
                or len(key) > 4
                or str(int(key)) != key
                or int(key) >= self._manifest["num_classes"]
            ):
                raise ValueError("Invalid report class index")
            counts = _counts(metrics)
            result[key] = counts
            micro = micro + counts
        if _counts(row["micro"]) != micro:
            raise ValueError("Micro counts disagree with per-class counts")
        capacity = self._manifest["max_boxes_per_frame"]
        if (
            micro.true_positives + micro.false_negatives > frames * capacity
            or micro.true_positives + micro.false_positives > aligned * capacity
        ):
            raise ValueError("Object counts exceed reported frame capacity")
        return result

    def __iter__(self) -> "SessionReportReader":
        return self

    def __next__(self) -> dict:
        if self._failed:
            raise ValueError("Report reader cannot resume after a validation failure")
        if self._complete:
            raise StopIteration
        try:
            row = self._read_json()
            if row.get("kind") == "end":
                self._finish(row)
            else:
                return self._session(row)
        except (ValueError, OSError, TypeError):
            self._failed = True
            raise
        raise StopIteration

    def _session(self, row: dict) -> dict:
        counts = self._validate_summary(row, {"kind", "session_id"})
        if row["kind"] != "session" or row["frames_evaluated"] == 0:
            raise ValueError("Expected a nonempty annotated session")
        session = row["session_id"]
        validate_session(session)
        if self._last_session is not None and session <= self._last_session:
            raise ValueError("Report sessions must be strictly sorted")
        for key, value in counts.items():
            self._totals[key] = self._totals.get(key, Counts()) + value
        for key in _COVERAGE:
            self._coverage[key] += row[key]
        self.sessions += 1
        self._last_session = session
        return row

    def _finish(self, row: dict) -> None:
        if (
            set(row) != {"kind", "sessions", "summary"}
            or _count(row["sessions"]) != self.sessions
            or not isinstance(row["summary"], dict)
        ):
            raise ValueError("Invalid session report completion record")
        summary = row["summary"]
        counts = self._validate_summary(
            summary,
            {
                "evaluation_scope",
                "sessions_evaluated",
                "reference_sha256",
                "prediction_sha256",
                "prediction_score_floor",
            },
        )
        if (
            summary["evaluation_scope"] != _SCOPE
            or _count(summary["sessions_evaluated"]) != self.sessions
            or any(summary[key] != value for key, value in self._coverage.items())
            or counts != self._totals
        ):
            raise ValueError("Report totals disagree with session rows")
        for key in ("reference_sha256", "prediction_sha256"):
            if not isinstance(summary[key], str) or not _HASH.fullmatch(summary[key]):
                raise ValueError("Invalid dataset fingerprint")
        if (
            not 0
            <= _number(summary["prediction_score_floor"])
            <= self._manifest["score_threshold"]
        ):
            raise ValueError("Invalid report export score floor")
        if self.stream.read(1):
            raise ValueError("Trailing data after report completion")
        self._summary = summary
        self._complete = True

    @property
    def summary(self) -> dict:
        summary = self._summary
        if not self._complete or summary is None:
            raise RuntimeError("Session report has not been fully validated")
        # Return fresh containers: a caller cannot mutate the verified footer.
        return {
            **summary,
            "micro": dict(summary["micro"]),
            "per_class": {k: dict(v) for k, v in summary["per_class"].items()},
        }

    @property
    def sha256(self) -> str:
        if not self._complete:
            raise RuntimeError("Session report has not been fully validated")
        return self._hash.hexdigest()
