"""Diagnose paired single-image review exports; never adjudicate or certify them."""

import argparse
from contextlib import ExitStack
import hashlib
import io
import json
from pathlib import Path
from typing import BinaryIO

from .corpus_audit import CorpusManifest, audit_corpus
from .object_dataset import FrameReader, _JSONLReader, new_output
from .review_agreement import compare_reviews


def _digest(stream: BinaryIO) -> str:
    result = hashlib.sha256()
    while block := stream.read(1024 * 1024):
        result.update(block)
    stream.seek(0)
    return result.hexdigest()


def inspect_review(manifest: BinaryIO, review: BinaryIO, *,
                   provenance_sha256: str, preliminary_sha256: str) -> dict:
    """Read complete seekable streams under the existing one-image export profile.

    Binding digests must come from the custodian's original files, independently
    of the review. Self-attestation and a digest do not establish human authorship.
    Unknown/pending images must have no reference row, including an empty one.
    """
    for digest in (provenance_sha256, preliminary_sha256):
        if (not isinstance(digest, str) or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)):
            raise ValueError("Invalid independent binding digest")
    inventory = CorpusManifest(manifest)
    sessions = list(inventory.sessions())
    if any(s.frame_count != 1 for s in sessions):
        raise ValueError("Review intake requires single-image sessions")
    header = _JSONLReader(review)._read_json()
    metadata = header.get("metadata")
    expected = dict(prepared_manifest_sha256=inventory.sha256,
                    prepared_provenance_sha256=provenance_sha256,
                    preliminary_sha256=preliminary_sha256)
    if not isinstance(metadata, dict) or any(metadata.get(k) != v for k, v in expected.items()):
        raise ValueError("Review is not bound to the independent source files")
    partitions = {s.partition for s in sessions}
    if (len(partitions) != 1 or not isinstance(metadata.get("partition"), str)
            or metadata["partition"] not in partitions):
        raise ValueError("Review partition does not match the inventory")
    decisions = metadata.get("decisions")
    if not isinstance(decisions, list) or len(decisions) != len(sessions):
        raise ValueError("Incomplete review decision inventory")
    counts = dict(reviewed=0, uncertain=0, pending=0)
    by_id = {}
    for session, decision in zip(sessions, decisions):
        if (not isinstance(decision, dict) or set(decision) != {"session_id", "decision"}
                or decision["session_id"] != session.session_id
                or not isinstance(decision["decision"], str)
                or decision["decision"] not in counts):
            raise ValueError("Invalid or unordered review decisions")
        by_id[session.session_id] = decision["decision"]
        counts[decision["decision"]] += 1
    if (type(metadata.get("complete_review")) is not bool
            or metadata["complete_review"] != (counts["reviewed"] == len(sessions))):
        raise ValueError("Review completeness contradicts decisions")
    review.seek(0)
    reader = FrameReader(review, "reference")
    rows = empty = boxes = 0
    for row in reader:
        if (row.frame_index != 0 or by_id.get(row.session_id) != "reviewed"):
            raise ValueError("Reference row for an unknown or unreviewed image")
        rows += 1
        empty += not row.reference
        boxes += len(row.reference)
    if rows != counts["reviewed"]:
        raise ValueError("Reviewed decisions lack their reference rows")
    manifest.seek(0)
    review.seek(0)
    audit = audit_corpus(manifest, review)
    if audit["manifest_sha256"] != inventory.sha256 or audit["annotation_sha256"] != reader.sha256:
        raise ValueError("Input changed during review intake")
    ai_claimed = (metadata.get("reviewer_type") == "AI"
                  or metadata.get("experimental") is True
                  or metadata.get("human_attestation") is False
                  or "ai" in str(metadata.get("review_status", "")).lower().split("_"))
    return dict(review_sha256=reader.sha256, manifest_sha256=inventory.sha256,
                declared_sessions=len(sessions), partition=sessions[0].partition,
                decisions=counts, reference_rows=rows, explicit_empty_rows=empty,
                boxes=boxes, experimental_or_nonhuman_declared=ai_claimed,
                human_identity_verified=False, independent_review_verified=False,
                usable_as_final_reference=False, corpus_audit=audit)


def compare_intake(manifest: BinaryIO, provenance: BinaryIO, preliminary: BinaryIO,
                   review_a: BinaryIO, review_b: BinaryIO, *, min_iou: float) -> dict:
    """Check receipt bindings and reuse the existing neutral agreement evaluator."""
    binding = dict(provenance_sha256=_digest(provenance), preliminary_sha256=_digest(preliminary))
    left = inspect_review(manifest, review_a, **binding)
    manifest.seek(0)
    right = inspect_review(manifest, review_b, **binding)
    for stream in (manifest, review_a, review_b):
        stream.seek(0)
    report = io.StringIO()
    comparison = compare_reviews(manifest, review_a, review_b, min_iou=min_iou, report=report)
    if (comparison["manifest_sha256"] != left["manifest_sha256"]
            or comparison["manifest_sha256"] != right["manifest_sha256"]
            or comparison["review_a_sha256"] != left["review_sha256"]
            or comparison["review_b_sha256"] != right["review_sha256"]):
        raise ValueError("Input changed during paired intake")
    discrepancies = [json.loads(line) for line in report.getvalue().splitlines()[1:-1]]
    return dict(schema_version=1, scope="single_image_review_intake_diagnostic",
                source_bindings=binding, review_a=left, review_b=right,
                comparison=comparison, discrepancies=discrepancies,
                final_reference_created=False, independent_review_verified=False,
                rights_verified=False, media_alignment_verified=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "provenance", "preliminary", "review-a", "review-b", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--min-iou", type=float, required=True)
    args = parser.parse_args()
    try:
        with ExitStack() as stack:
            streams = [stack.enter_context(path.open("rb")) for path in (
                args.manifest, args.provenance, args.preliminary, args.review_a, args.review_b)]
            result = compare_intake(*streams, min_iou=args.min_iou)
            with new_output(args.report) as report:
                json.dump(result, report, allow_nan=False, sort_keys=True, indent=2)
                report.write("\n")
    except (ValueError, OSError):
        parser.exit(1, "Review intake: invalid input or I/O failure; no completed report\n")


if __name__ == "__main__":
    main()
