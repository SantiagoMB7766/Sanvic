"""Strict offline reconciliation before paired group comparison."""

from collections import Counter
from dataclasses import dataclass
from typing import BinaryIO

from .corpus_audit import CorpusManifest, PARTITIONS
from .object_dataset import FrameReader
from .object_evaluation import Counts
from .session_reports import SessionReportReader


@dataclass(frozen=True, slots=True)
class GroupCounts:
    baseline: Counts = Counts()
    candidate: Counts = Counts()
    frames: int = 0
    baseline_aligned: int = 0
    candidate_aligned: int = 0

    @property
    def baseline_missing(self) -> int:
        return self.frames - self.baseline_aligned

    @property
    def candidate_missing(self) -> int:
        return self.frames - self.candidate_aligned


@dataclass(frozen=True, slots=True)
class ReconciledGroups:
    partition: str
    manifest_sha256: str
    reference_sha256: str
    baseline_report_sha256: str
    candidate_report_sha256: str
    groups: dict[str, GroupCounts]


def _check_row(row: dict | None, session_id: str, frames: int,
               support: Counter[str]) -> Counts:
    if row is None or row["session_id"] != session_id:
        raise ValueError("Report session differs from selected inventory")
    if row["frames_evaluated"] != frames:
        raise ValueError("Report frame count differs from annotations")
    classes = row["per_class"]
    # Prediction-only classes are valid, but cannot create reference support.
    for key in support.keys() | classes.keys():
        metrics = classes.get(key)
        count = 0 if metrics is None else (
            metrics["true_positives"] + metrics["false_negatives"]
        )
        if count != support[key]:
            raise ValueError("Report reference class support differs from annotations")
    micro = row["micro"]
    return Counts(micro["true_positives"], micro["false_positives"],
                  micro["false_negatives"])


def reconcile_group_reports(
    manifest: BinaryIO, annotations: BinaryIO, baseline: BinaryIO,
    candidate: BinaryIO, *, partition: str,
) -> ReconciledGroups:
    """Require complete annotations for exactly one selected partition.

    All four streams must validate to EOF before any result is returned.
    No video is read, and group declarations or hashes cannot establish
    independent sampling, rights, or correctness of predictions.
    """
    if partition not in PARTITIONS:
        raise ValueError("Invalid selected partition")
    left, right = SessionReportReader(baseline), SessionReportReader(candidate)
    config = left.manifest
    if config != right.manifest or config["partition"] != partition:
        raise ValueError("Reports require identical parameters and selected partition")
    inventory = CorpusManifest(manifest)
    refs = FrameReader(annotations, "reference", num_classes=config["num_classes"],
                       max_boxes=config["max_boxes_per_frame"])
    frame = next(refs, None)
    a, b = next(left, None), next(right, None)
    partitions: dict[str, str] = {}
    digests: set[str] = set()
    groups: dict[str, GroupCounts] = {}
    for session in inventory.sessions():
        previous = partitions.setdefault(session.group_id, session.partition)
        if previous != session.partition:
            raise ValueError("Corpus group crosses partitions")
        if session.video_sha256 in digests:
            raise ValueError("Duplicate declared video SHA-256")
        digests.add(session.video_sha256)
        if frame is not None and frame.session_id < session.session_id:
            raise ValueError("Annotation session absent from inventory")
        if session.partition != partition:
            if frame is not None and frame.session_id == session.session_id:
                raise ValueError("Annotations include a different partition")
            continue

        support: Counter[str] = Counter()
        observed = 0
        while frame is not None and frame.session_id == session.session_id:
            if frame.frame_index != observed or observed >= session.frame_count:
                raise ValueError("Selected session annotations incomplete or out of range")
            support.update(str(item.class_id) for item in frame.reference)
            observed += 1
            frame = next(refs, None)
        if observed != session.frame_count:
            raise ValueError("Selected session annotations incomplete or out of range")
        ca = _check_row(a, session.session_id, observed, support)
        cb = _check_row(b, session.session_id, observed, support)
        # _check_row rejects None; explicit guards narrow types for static analysis.
        if a is None or b is None:
            raise ValueError("Missing selected session report")
        old = groups.get(session.group_id, GroupCounts())
        groups[session.group_id] = GroupCounts(
            old.baseline + ca, old.candidate + cb, old.frames + observed,
            old.baseline_aligned + a["aligned_prediction_frames"],
            old.candidate_aligned + b["aligned_prediction_frames"],
        )
        a, b = next(left, None), next(right, None)
    if frame is not None or a is not None or b is not None:
        raise ValueError("Unexpected annotation or report session")
    if not groups:
        raise ValueError("Selected partition has no sessions")
    digest = refs.sha256
    if left.summary["reference_sha256"] != digest or right.summary["reference_sha256"] != digest:
        raise ValueError("Report reference fingerprint differs from annotations")
    if inventory.sha256 is None:
        raise RuntimeError("Manifest did not complete")
    return ReconciledGroups(partition, inventory.sha256, digest, left.sha256,
                            right.sha256, groups)
