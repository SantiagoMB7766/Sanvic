"""Replay grouped development catalogs with a shared, in-memory DINOv2 cache."""

import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import InsufficientDetail, InvalidCrop, recognize
from sanvic.recognition_catalog import CatalogSnapshot, RecognitionCatalog
from tools.dinov2_lab import MODEL_ID, MODEL_SHA256, DinoV2Embedding
from tools.recognition_lab import _BatchRow, _decode_image, _read_batch, _read_local, _set_opencv
from tools.visual_embedding_benchmark import _rank, _summary, _unit_rows

_IMAGE_BYTES = 8 * 1024**2
_LIMIT = 2048
_UNKNOWN = "unknown"


@dataclass(frozen=True)
class _Image:
    row: _BatchRow
    digest: bytes


def _read_stages(specifications: list[str]) -> dict[str, tuple[list[_Image], list[_Image]]]:
    stages = {}
    identities: dict[str, tuple[str, str, bytes]] = {}
    groups: dict[str, str] = {}
    hashes: dict[bytes, str] = {}
    known: dict[str, str] = {}
    paths: dict[Path, bytes] = {}
    for specification in specifications:
        name, separator, path = specification.partition("=")
        if not separator or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", name) or name in stages:
            raise ValueError("use unique --stage NAME=CSV arguments")
        support, queries = _read_batch(Path(path), max_examples=512)
        if len({row.label for row in support}) < 2:
            raise ValueError(f"{name}: expected at least two labels")
        stage: tuple[list[_Image], list[_Image]] = ([], [])
        for index, (split, rows) in enumerate((("example", support), ("query", queries))):
            for row in rows:
                digest = paths.get(row.path)
                if digest is None:
                    digest = hashlib.sha256(_read_local(row.path, _IMAGE_BYTES)).digest()
                    paths[row.path] = digest
                identity = (split, row.group, digest)
                if identities.setdefault(row.id, identity) != identity:
                    raise ValueError(f"{row.id}: role, group, or image changed across stages")
                if groups.setdefault(row.group, split) != split:
                    raise ValueError(f"{row.group}: group spans examples and queries across stages")
                if hashes.setdefault(digest, row.id) != row.id:
                    raise ValueError(f"{row.id}: duplicate image bytes under different IDs")
                if row.label != _UNKNOWN and known.setdefault(row.id, row.label) != row.label:
                    raise ValueError(f"{row.id}: reference label changed across stages")
                if len(hashes) > _LIMIT:
                    raise ValueError("combined study exceeds the unique image limit")
                stage[index].append(_Image(row, digest))
        stages[name] = stage
    return stages


class _Embeddings:
    def __init__(self, extractor: DinoV2Embedding) -> None:
        self.extractor = extractor
        self.vectors: dict[bytes, np.ndarray | None] = {}

    def get(self, entry: _Image) -> np.ndarray | None:
        if entry.digest not in self.vectors:
            raw = _read_local(entry.row.path, _IMAGE_BYTES)
            if hashlib.sha256(raw).digest() != entry.digest:
                raise ValueError(f"{entry.row.id}: crop bytes changed after study admission")
            try:
                vector = self.extractor.extract(_decode_image(raw))
            except (InvalidCrop, InsufficientDetail):
                vector = None
            self.vectors[entry.digest] = vector
        return self.vectors[entry.digest]


def _metrics(rows: list[dict], accepted: set[str]) -> dict:
    summary = _summary(rows, accepted.intersection(row["id"] for row in rows))
    count = summary["correct"] + summary["wrong_class"] + summary["false_acceptance"]
    return {
        **summary, "accepted": count, "coverage": count / len(rows) if rows else None,
        "accepted_precision": summary["correct"] / count if count else None,
    }


def _outcomes(rows: list[dict], similarity: float, margin: float) -> dict:
    policies: dict[str, set[str]] = {"similarity": set(), "margin": set(), "both": set()}
    for row in rows:
        if row["candidate"] is None:
            continue
        if row["similarity"] > similarity:
            policies["similarity"].add(row["id"])
        if row["margin"] > margin:
            policies["margin"].add(row["id"])
    policies["both"] = policies["similarity"] & policies["margin"]
    result = {}
    by_label = defaultdict(list)
    by_group = defaultdict(list)
    for row in rows:
        by_label[row["expected"]].append(row)
        by_group[row["group"]].append(row)
    for policy, accepted in policies.items():
        confusion = defaultdict(Counter)
        for row in rows:
            column = row["candidate"] if row["id"] in accepted else "(abstained)"
            confusion[row["expected"]][column] += 1
        result[policy] = {
            "overall": _metrics(rows, accepted),
            "confusion": dict(confusion),
            "by_label": {key: _metrics(items, accepted) for key, items in by_label.items()},
            "by_group": {key: _metrics(items, accepted) for key, items in by_group.items()},
        }
    return {"policies": result, "results": [{**row, "accepted_by": [
        policy for policy, accepted in policies.items() if row["id"] in accepted
    ]} for row in rows]}


def _stage(
    examples: list[_Image], queries: list[_Image], cache: _Embeddings,
    similarity: float, margin: float, *, snapshot: CatalogSnapshot | None = None,
) -> dict:
    prototypes = ObjectPrototypes(cache.extractor.dimension, max_examples=512)
    support_groups = defaultdict(set)
    for item in examples:
        vector = cache.get(item)
        if vector is None:
            raise ValueError(f"{item.row.id}: insufficient detail or invalid example")
        prototypes.add(item.row.label, vector)
        support_groups[item.row.label].add(item.row.group)
    sums = prototypes.sums()
    labels = list(sums)
    centers = _unit_rows(np.asarray(list(sums.values())))
    query_vectors = [cache.get(item) for item in queries]
    rankable = [vector for vector in query_vectors if vector is not None]
    scores = iter(_unit_rows(np.stack(rankable)) @ centers.T if rankable else ())
    rows = []
    for item, vector in zip(queries, query_vectors, strict=True):
        rank = (_rank(labels, next(scores), item.row.label) if vector is not None else
                dict(candidate=None, runner_up=None, similarity=None, margin=None, genuine_gap=None))
        rows.append({"id": item.row.id, "group": item.row.group,
                     "expected": item.row.label, **rank})
    report = {
        "example_counts": prototypes.counts(),
        "example_groups": len({item.row.group for item in examples}),
        "example_groups_by_label": {label: len(groups) for label, groups in support_groups.items()},
        **_outcomes(rows, similarity, margin),
    }
    if snapshot is not None:
        restored = snapshot.prototypes
        if restored.counts() != prototypes.counts() or restored.sums() != sums:
            raise ValueError("persisted counts or sums differ from the study stage")
        cuts = {"min_similarity": similarity, "min_margin": margin}
        for vector in rankable:
            if recognize(restored, vector, **cuts) != recognize(prototypes, vector, **cuts):
                raise ValueError("persisted prediction differs from the in-memory prediction")
        report["persistent_parity"] = {
            "revision": snapshot.revision, "compared_predictions": len(rankable),
            "unrankable_queries": len(query_vectors) - len(rankable),
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--stage", action="append", required=True, metavar="NAME=CSV")
    parser.add_argument("--similarity", type=float, required=True)
    parser.add_argument("--margin", type=float, required=True)
    parser.add_argument("--verify-catalog", metavar="NAME=FILE",
                        help="compare a persisted DINOv2 catalog against the named stage")
    args = parser.parse_args()
    if not (math.isfinite(args.similarity) and -1 <= args.similarity <= 1
            and math.isfinite(args.margin) and 0 <= args.margin <= 2):
        parser.error("cuts must be finite and in their cosine ranges")
    if len(args.stage) > 6:
        parser.error("provide at most six grouped development stages")
    try:
        stages = _read_stages(args.stage)
        name_to_verify = None
        snapshot = None
        if args.verify_catalog is not None:
            name_to_verify, separator, path = args.verify_catalog.partition("=")
            if not separator or name_to_verify not in stages or not path:
                raise ValueError("verify-catalog requires an existing stage name and catalog file")
            snapshot = RecognitionCatalog(Path(path), extractor="dinov2-small").load()
        _set_opencv()
        cache = _Embeddings(DinoV2Embedding(args.weights, letterbox=True))
        outputs = {name: _stage(*stage, cache, args.similarity, args.margin,
                               snapshot=snapshot if name == name_to_verify else None)
                   for name, stage in stages.items()}
    except (OSError, ValueError, ImportError) as error:
        parser.error(str(error))
    print(json.dumps({"model": MODEL_ID, "weights_sha256": MODEL_SHA256,
                      "preprocessing": "letterbox224", "embedding_dimension": cache.extractor.dimension,
                      "similarity_cut": args.similarity, "margin_cut": args.margin,
                      "unique_embeddings_attempted": len(cache.vectors), "stages": outputs},
                     allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
