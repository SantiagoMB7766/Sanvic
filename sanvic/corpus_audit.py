"""Audit local corpus metadata and object annotations without decoding video."""

import argparse
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import BinaryIO, TypedDict

from .object_dataset import FrameReader, _JSONLReader, new_output, validate_session


PARTITIONS = ("train", "validation", "test")
MAX_SESSIONS = 10000
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class CorpusSession:
    session_id: str
    group_id: str
    partition: str
    video_sha256: str
    frame_count: int


class _PartitionTotals(TypedDict):
    groups: int
    sessions: int
    declared_frames: int
    annotated_frames: int
    missing_annotation_frames: int
    fully_annotated_sessions: int
    partially_annotated_sessions: int
    negative_sessions: int
    sessions_without_annotations: int
    per_class: dict[str, dict[str, int]]


class CorpusManifest(_JSONLReader):
    """Strict, ordered inventory of declared clips; it never opens media paths."""

    def __init__(self, stream: BinaryIO) -> None:
        super().__init__(stream)
        header = self._read_json()
        if (
            set(header) != {"kind", "schema_version"}
            or header["kind"] != "corpus_manifest"
            or type(header["schema_version"]) is not int
            or header["schema_version"] != 1
        ):
            raise ValueError("Invalid corpus manifest header")
        self.sha256: str | None = None

    def sessions(self) -> Iterator[CorpusSession]:
        last_id = ""
        count = 0
        while True:
            row = self._read_json()
            if row.get("kind") == "end":
                if (
                    set(row) != {"kind", "sessions"}
                    or type(row["sessions"]) is not int
                    or row["sessions"] != count
                    or not count
                    or self.stream.read(1)
                ):
                    raise ValueError("Invalid corpus footer, session count or trailing data")
                self.sha256 = self._hash.hexdigest()
                return
            if (
                set(row)
                != {"kind", "session_id", "group_id", "partition", "video_sha256", "frame_count"}
                or row["kind"] != "session"
                or type(row["frame_count"]) is not int
                or not 1 <= row["frame_count"] < 2**63
                or row["partition"] not in PARTITIONS
                or not isinstance(row["video_sha256"], str)
                or not _SHA256.fullmatch(row["video_sha256"])
            ):
                raise ValueError("Invalid corpus session schema")
            validate_session(row["session_id"])
            validate_session(row["group_id"])
            if row["session_id"] <= last_id:
                raise ValueError("Corpus sessions must be unique and strictly ordered")
            last_id = row["session_id"]
            count += 1
            if count > MAX_SESSIONS:
                raise ValueError("Corpus exceeds session capacity")
            yield CorpusSession(
                last_id,
                row["group_id"],
                row["partition"],
                row["video_sha256"],
                row["frame_count"],
            )


def audit_corpus(manifest: BinaryIO, annotations: BinaryIO) -> dict:
    """Validate both complete streams, retaining only fingerprints and counters."""
    return _audit_corpus(manifest, annotations)


def _audit_corpus(
    manifest: BinaryIO, annotations: BinaryIO, *,
    on_session: Callable[[CorpusSession, bool, set[int]], None] | None = None,
) -> dict:
    """Optional private callback after each session; publish only after both footers."""
    inventory = CorpusManifest(manifest)
    labels = FrameReader(annotations, "reference")
    frame = next(labels, None)
    groups: dict[str, str] = {}
    fingerprints: set[str] = set()
    partitions: dict[str, _PartitionTotals] = {
        part: {
            "groups": 0,
            "sessions": 0,
            "declared_frames": 0,
            "annotated_frames": 0,
            "missing_annotation_frames": 0,
            "fully_annotated_sessions": 0,
            "partially_annotated_sessions": 0,
            "negative_sessions": 0,
            "sessions_without_annotations": 0,
            "per_class": {},
        }
        for part in PARTITIONS
    }
    for session in inventory.sessions():
        totals = partitions[session.partition]
        if session.group_id not in groups:
            groups[session.group_id] = session.partition
            totals["groups"] += 1
        if groups[session.group_id] != session.partition:
            raise ValueError("Corpus group crosses partitions")
        if session.video_sha256 in fingerprints:
            raise ValueError("Duplicate declared video SHA-256")
        fingerprints.add(session.video_sha256)
        if frame is not None and frame.session_id < session.session_id:
            raise ValueError("Annotation session is absent from corpus manifest")

        annotated = 0
        observed_classes: set[int] = set()
        per_class = totals["per_class"]
        while frame is not None and frame.session_id == session.session_id:
            if frame.frame_index >= session.frame_count:
                raise ValueError("Annotation index exceeds declared frame count")
            annotated += 1
            frame_classes = set()
            for item in frame.reference:
                key = str(item.class_id)
                support = per_class.get(key)
                if support is None:
                    support = per_class[key] = {"instances": 0, "frames": 0, "sessions": 0}
                support["instances"] += 1
                frame_classes.add(item.class_id)
            for class_id in frame_classes:
                per_class[str(class_id)]["frames"] += 1
            observed_classes.update(frame_classes)
            frame = next(labels, None)
        for class_id in observed_classes:
            per_class[str(class_id)]["sessions"] += 1

        totals["sessions"] += 1
        totals["declared_frames"] += session.frame_count
        totals["annotated_frames"] += annotated
        totals["missing_annotation_frames"] += session.frame_count - annotated
        complete = annotated == session.frame_count
        totals["fully_annotated_sessions"] += int(complete)
        totals["partially_annotated_sessions"] += int(0 < annotated < session.frame_count)
        totals["negative_sessions"] += int(complete and not observed_classes)
        totals["sessions_without_annotations"] += int(annotated == 0)
        if on_session is not None:
            on_session(session, complete, observed_classes)
    if frame is not None:
        raise ValueError("Annotation session is absent from corpus manifest")
    return {
        "schema_version": 1,
        "manifest_sha256": inventory.sha256,
        "annotation_sha256": labels.sha256,
        "media_verified": False,
        "partitions": partitions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        with ExitStack() as stack:
            report = stack.enter_context(new_output(args.report)) if args.report else None
            manifest = stack.enter_context(args.manifest.open("rb"))
            annotations = stack.enter_context(args.annotations.open("rb"))
            result = audit_corpus(manifest, annotations)
            text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
            if report is not None:
                report.write(text)
        print(text, end="")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Corpus audit: {exc}\n")


if __name__ == "__main__":
    main()
