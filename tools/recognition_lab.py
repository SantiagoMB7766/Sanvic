"""Learn inanimate object categories from local PNG/JPEG crops and classify a query."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import stat
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import (
    MODEL_ID,
    MODEL_SHA256,
    InsufficientDetail,
    InvalidCrop,
    MobileNetEmbedding,
    RecognitionResult,
    recognize,
)

_MAX_IMAGE_BYTES = 8 * 1024**2
_MAX_EXAMPLES = 64
_MAX_QUERIES = 512
_MAX_MANIFEST_BYTES = 128 * 1024
_UNKNOWN = "unknown"


def _read_local(path: Path, limit: int) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError(f"expected a nonempty local regular file within {limit} bytes")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            payload = handle.read(info.st_size + 1)
    finally:
        os.close(descriptor)
    if len(payload) != info.st_size:
        raise ValueError("file size changed during read")
    return payload


def _decode_image(payload: bytes) -> np.ndarray:
    if not payload.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError("expected PNG or JPEG bytes")
    frame = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8),
                         cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    if frame is None:
        raise ValueError("image could not be decoded")
    return frame


@dataclass(frozen=True)
class _BatchRow:
    id: str
    group: str
    label: str
    path: Path


def _read_batch(path: Path) -> tuple[list[_BatchRow], list[_BatchRow]]:
    source = io.StringIO(_read_local(path, _MAX_MANIFEST_BYTES).decode("utf-8"), newline="")
    reader = csv.reader(source, strict=True)
    if next(reader, None) != ["id", "split", "group", "label", "path"]:
        raise ValueError("expected CSV header id,split,group,label,path")

    splits: dict[str, list[_BatchRow]] = {"example": [], "query": []}
    ids: set[str] = set()
    paths: set[Path] = set()
    groups: dict[str, str] = {}
    root = path.resolve().parent
    for fields in reader:
        if len(fields) != 5:
            raise ValueError(f"expected five fields at CSV line {reader.line_num}")
        ident, split, group, label, filename = fields
        if split not in splits or not all(
            re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", value) for value in (ident, group)
        ) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", label):
            raise ValueError(f"invalid ID, split, group or label at CSV line {reader.line_num}")
        if split == "example" and label == _UNKNOWN:
            raise ValueError("unknown is reserved for queries")
        relative = Path(filename)
        image = (root / relative).resolve()
        if not filename or relative.anchor or not image.is_relative_to(root) or image == root:
            raise ValueError("image paths must be relative to and contained by the CSV directory")
        if ident in ids or image in paths:
            raise ValueError("duplicate ID or image path")
        if groups.setdefault(group, split) != split:
            raise ValueError(f"group {group!r} spans examples and queries")
        ids.add(ident)
        paths.add(image)
        splits[split].append(_BatchRow(ident, group, label, image))

    examples, queries = splits["example"], splits["query"]
    if not 1 <= len(examples) <= _MAX_EXAMPLES or not 1 <= len(queries) <= _MAX_QUERIES:
        raise ValueError(f"expected 1–{_MAX_EXAMPLES} examples and 1–{_MAX_QUERIES} queries")
    labels = {row.label for row in examples}
    if any(row.label not in labels and row.label != _UNKNOWN for row in queries):
        raise ValueError("query labels must be learned labels or explicitly unknown")
    return examples, queries


def _outcome(expected: str, result: RecognitionResult) -> str:
    if result.reason == "invalid_image":
        return "invalid_image"
    if expected == _UNKNOWN:
        return "correct_abstention" if result.label is None else "false_acceptance"
    if result.label is None:
        return "missed_known"
    return "correct" if result.label == expected else "wrong_class"


def _run_batch(
    extractor: MobileNetEmbedding, examples: list[_BatchRow], queries: list[_BatchRow],
    *, min_similarity: float, min_margin: float,
) -> tuple[dict, int]:
    catalog = ObjectPrototypes(extractor.dimension, max_examples=_MAX_EXAMPLES)
    seen: set[bytes] = set()
    for row in examples:
        try:
            payload = _read_local(row.path, _MAX_IMAGE_BYTES)
            digest = hashlib.sha256(payload).digest()
            if digest in seen:
                raise ValueError("duplicate image bytes")
            seen.add(digest)
            catalog.add(row.label, extractor.extract(_decode_image(payload)))
        except (ValueError, OSError, cv2.error) as error:
            raise ValueError(f"example {row.id}: {error}") from error

    rows = []
    counts: Counter[str] = Counter()
    outcomes: dict[str, Counter[str]] = {
        label: Counter() for label in sorted({row.label for row in examples + queries})
    }
    matrix: dict[str, Counter[str]] = {label: Counter() for label in outcomes}
    for row in queries:
        try:
            payload = _read_local(row.path, _MAX_IMAGE_BYTES)
        except (ValueError, OSError):
            image = None
        else:
            digest = hashlib.sha256(payload).digest()
            if digest in seen:
                raise ValueError(f"query {row.id}: duplicate image bytes")
            seen.add(digest)
            try:
                image = _decode_image(payload)
            except (ValueError, cv2.error):
                image = None

        result = RecognitionResult(None, None, None, None, "invalid_image")
        if image is not None:
            try:
                vector = extractor.extract(image)
            except InsufficientDetail:
                result = RecognitionResult(None, None, None, None, "insufficient_detail")
            except InvalidCrop:
                pass
            else:
                result = recognize(catalog, vector, min_similarity=min_similarity, min_margin=min_margin)
        outcome = _outcome(row.label, result)
        counts[outcome] += 1
        outcomes[row.label][outcome] += 1
        column = result.label or ("(invalid)" if outcome == "invalid_image" else "(abstained)")
        matrix[row.label][column] += 1
        rows.append({"id": row.id, "group": row.group, "expected": row.label,
                     **asdict(result), "outcome": outcome})

    example_counts = Counter(row.label for row in examples)
    accepted = counts["correct"] + counts["wrong_class"] + counts["false_acceptance"]
    return {
        "model": MODEL_ID,
        "model_sha256": MODEL_SHA256,
        "embedding_dimension": extractor.dimension,
        "min_similarity": min_similarity,
        "min_margin": min_margin,
        "examples": len(examples),
        "example_groups": len({row.group for row in examples}),
        "queries": len(queries),
        "query_groups": len({row.group for row in queries}),
        "accepted": accepted,
        "coverage": accepted / len(queries),
        "accepted_precision": counts["correct"] / accepted if accepted else None,
        "outcomes": dict(counts),
        "by_category": {
            label: {"examples": example_counts[label], "queries": sum(values.values()),
                    "outcomes": dict(values)}
            for label, values in outcomes.items()
        },
        "confusion": {label: dict(values) for label, values in matrix.items()},
        "results": rows,
    }, 2 if counts["invalid_image"] else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--example", action="append", metavar="LABEL=FILE")
    mode.add_argument("--batch", type=Path, metavar="CSV", help="evaluate grouped labeled crops")
    parser.add_argument("--image", type=Path)
    parser.add_argument("--compare", type=Path, help="optionally compare the query with this crop")
    parser.add_argument("--min-similarity", type=float, required=True)
    parser.add_argument("--min-margin", type=float, required=True)
    args = parser.parse_args(argv)
    if args.batch is not None and (args.image is not None or args.compare is not None):
        parser.error("--image and --compare apply only with --example")
    if args.batch is None and args.image is None:
        parser.error("--example requires --image")
    if args.example and len(args.example) > _MAX_EXAMPLES:
        parser.error(f"provide at most {_MAX_EXAMPLES} examples")
    if not (-1 <= args.min_similarity <= 1 and 0 <= args.min_margin <= 2):
        parser.error("thresholds must be finite and in their cosine ranges")
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    if args.batch is not None:
        try:
            examples, queries = _read_batch(args.batch)
            report, status = _run_batch(
                MobileNetEmbedding(args.weights), examples, queries,
                min_similarity=args.min_similarity, min_margin=args.min_margin,
            )
        except (ValueError, OSError, cv2.error, csv.Error, RuntimeError) as error:
            parser.error(str(error))
        print(json.dumps(report, allow_nan=False))
        return status

    try:
        extractor = MobileNetEmbedding(args.weights)
        catalog = ObjectPrototypes(extractor.dimension, max_examples=_MAX_EXAMPLES)
        for example in args.example:
            label, separator, path = example.partition("=")
            if not separator or not path:
                raise ValueError("expected --example LABEL=FILE")
            catalog.add(label, extractor.extract(_decode_image(_read_local(Path(path), _MAX_IMAGE_BYTES))))
    except (ValueError, OSError, cv2.error) as error:
        parser.error(str(error))

    status = 0
    pair_similarity = None
    try:
        image = _decode_image(_read_local(args.image, _MAX_IMAGE_BYTES))
    except (ValueError, OSError, cv2.error):
        result = RecognitionResult(None, None, None, None, "invalid_image")
        status = 2
    else:
        try:
            vector = extractor.extract(image)
        except InsufficientDetail:
            result = RecognitionResult(None, None, None, None, "insufficient_detail")
        except InvalidCrop:
            result = RecognitionResult(None, None, None, None, "invalid_image")
            status = 2
        except (ValueError, cv2.error) as error:
            parser.error(f"query crop or model output: {error}")
        else:
            result = recognize(catalog, vector, min_similarity=args.min_similarity,
                               min_margin=args.min_margin)
            if args.compare is not None:
                try:
                    other = extractor.extract(_decode_image(_read_local(args.compare, _MAX_IMAGE_BYTES)))
                except (ValueError, OSError, cv2.error) as error:
                    parser.error(f"comparison image: {error}")
                pair_similarity = float(np.clip(np.dot(vector, other), -1.0, 1.0))

    print(json.dumps({
        "model": MODEL_ID,
        "model_sha256": MODEL_SHA256,
        "embedding_dimension": extractor.dimension,
        **asdict(result),
        "abstained": result.label is None,
        "pair_similarity": pair_similarity,
    }, allow_nan=False))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
