"""Explore extractors and classifiers on one local, grouped development batch."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from typing import Protocol

import cv2
import numpy as np

from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import (
    MODEL_ID, MODEL_SHA256, InsufficientDetail, InvalidCrop, MobileNetEmbedding, recognize,
)
from sanvic.resources import peak_rss_bytes
from tools import dinov2_lab
from tools.recognition_lab import _BatchRow, _decode_image, _read_batch, _read_local, _set_opencv

_MAX_EXAMPLES = 512
_UNKNOWN = "unknown"


class _Extractor(Protocol):
    dimension: int

    def extract(self, crop: np.ndarray) -> np.ndarray: ...


def _unit_rows(rows: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if not np.isfinite(rows).all() or np.any(norms <= 1e-12):
        raise ValueError("nonfinite or degenerate embedding or centroid")
    return rows / norms


def _two_centers(examples: np.ndarray) -> np.ndarray:
    # Singletons and pairs do not support drawing distinct class modes. For
    # larger classes, initialize by the least similar pair of exemplars.
    if len(examples) < 3:
        return _unit_rows(examples.sum(axis=0, keepdims=True))
    left, right = np.triu_indices(len(examples), k=1)
    distances = (examples @ examples.T)[left, right]
    first = int(np.argmin(distances))
    centers = examples[[left[first], right[first]]]
    for _ in range(5):
        membership = np.argmax(examples @ centers.T, axis=1)
        for index in range(len(centers)):
            assigned = examples[membership == index]
            if len(assigned):
                total = assigned.sum(axis=0)
                norm = np.linalg.norm(total)
                if norm > 1e-12:
                    centers[index] = total / norm
    return centers


def _score_matrices(
    examples: list[_BatchRow], support: np.ndarray, queries: np.ndarray,
) -> tuple[ObjectPrototypes, list[str], dict[str, np.ndarray]]:
    prototypes = ObjectPrototypes(support.shape[1], max_examples=_MAX_EXAMPLES)
    for row, vector in zip(examples, support, strict=True):
        prototypes.add(row.label, vector)
    means = prototypes.sums()
    labels = list(means)
    unit_support = _unit_rows(support)
    unit_queries = _unit_rows(queries)
    groups = {label: unit_support[[row.label == label for row in examples]] for label in labels}
    matrices = {
        "mean": unit_queries @ _unit_rows(np.asarray(list(means.values()))).T,
        "two_centers": np.column_stack([
            (unit_queries @ _two_centers(groups[label]).T).max(axis=1) for label in labels
        ]),
        "nearest": np.column_stack([
            (unit_queries @ groups[label].T).max(axis=1) for label in labels
        ]),
    }
    return prototypes, labels, matrices


def _rank(labels: list[str], scores: np.ndarray, expected: str) -> dict:
    order = np.argsort(-scores, kind="stable")
    first, second = order[:2]
    margin = float(scores[first] - scores[second])
    genuine_gap = None
    if expected != _UNKNOWN:
        correct = labels.index(expected)
        rival = second if correct == first else first
        genuine_gap = float(scores[correct] - scores[rival])
    return {"candidate": labels[first] if margin > 0 else None, "runner_up": labels[second],
            "similarity": float(scores[first]), "margin": margin, "genuine_gap": genuine_gap}


def _accepted(rows: list[dict], confidence_key: str, *, limit: int,
              unknown_only: bool = False) -> set[str]:
    ranked = [row for row in rows if row["candidate"] is not None]
    limits = sorted((row[confidence_key] for row in ranked
                     if not unknown_only or row["expected"] == _UNKNOWN), reverse=True)
    # Leave all rows tied at the cutoff unaccepted instead of favoring their ID.
    cutoff = limits[limit] if len(limits) > limit else -np.inf
    return {row["id"] for row in ranked if row[confidence_key] > cutoff}


def _summary(rows: list[dict], accepted: set[str]) -> dict[str, int]:
    known = [row for row in rows if row["expected"] != _UNKNOWN]
    unknown = len(rows) - len(known)
    correct = [row for row in known if row["expected"] == row["candidate"]]
    accepted_known = sum(row["id"] in accepted for row in known)
    hits = sum(row["id"] in accepted for row in correct)
    false_accepts = len(accepted) - accepted_known
    return {
        "known": len(known), "unknown": unknown, "candidate_correct": len(correct),
        "correct": hits, "wrong_class": accepted_known - hits, "false_acceptance": false_accepts,
        "known_abstention": len(known) - accepted_known, "unknown_abstention": unknown - false_accepts,
        "groups": len({row["group"] for row in rows}),
    }


def _evaluate(
    rows: list[dict], unknown_budget: int, historical: set[str] | None,
) -> dict:
    policies = {"all_rankable": {row["id"] for row in rows if row["candidate"] is not None}}
    for confidence in ("similarity", "margin"):
        for percent in (50, 75):
            policies[f"{confidence}_coverage_{percent}"] = _accepted(
                rows, confidence, limit=len(rows) * percent // 100,
            )
        policies[f"{confidence}_unknown_budget"] = _accepted(
            rows, confidence, limit=unknown_budget, unknown_only=True,
        )
    if historical is not None:
        policies["historical_mobilenet_030_008"] = historical
    return {
        "policies": {name: _summary(rows, accepted) for name, accepted in policies.items()},
        "results": [{**row, "accepted_by": [name for name, accepted in policies.items()
                                          if row["id"] in accepted]} for row in rows],
    }


def _shorter(image: np.ndarray, target: int | None) -> np.ndarray:
    height, width = image.shape[:2]
    if target is None or min(height, width) <= target:
        return image
    ratio = target / min(height, width)
    return cv2.resize(image, (round(width * ratio), round(height * ratio)),
                      interpolation=cv2.INTER_AREA)


def _run(args: argparse.Namespace) -> dict:
    examples, queries = _read_batch(args.batch, max_examples=_MAX_EXAMPLES)
    if len({row.label for row in examples}) < 2:
        raise ValueError("at least two example labels are required")
    _set_opencv()
    started = perf_counter_ns()
    extractor: _Extractor
    if args.model == "mobilenet":
        extractor = MobileNetEmbedding(args.weights)
        model, digest, preprocessing = MODEL_ID, MODEL_SHA256, "letterbox224"
    else:
        extractor = dinov2_lab.DinoV2Embedding(args.weights, letterbox=args.dino_letterbox)
        model, digest = dinov2_lab.MODEL_ID, dinov2_lab.MODEL_SHA256
        preprocessing = "letterbox224" if args.dino_letterbox else "short256-center224"
    load_ns = perf_counter_ns() - started
    seen: set[bytes] = set()
    latencies = []
    elapsed_cpu = 0

    def embed(row: _BatchRow, *, query: bool) -> np.ndarray | None:
        nonlocal elapsed_cpu
        raw = _read_local(row.path, 8 * 1024**2)
        sha = hashlib.sha256(raw).digest()
        if sha in seen:
            raise ValueError(f"{row.id}: duplicate image bytes")
        seen.add(sha)
        image = _decode_image(raw)
        if query:
            image = _shorter(image, args.query_short_edge)
        wall, cpu = perf_counter_ns(), process_time_ns()
        try:
            vector = extractor.extract(image)
        except (InvalidCrop, InsufficientDetail) as error:
            if not query:
                raise ValueError(f"{row.id}: {error}") from error
            return None
        latencies.append(perf_counter_ns() - wall)
        elapsed_cpu += process_time_ns() - cpu
        return vector

    # Warm up one example before including it in the measured sequence.
    extractor.extract(_decode_image(_read_local(examples[0].path, 8 * 1024**2)))
    support = np.stack([embed(row, query=False) for row in examples])
    query_vectors = [embed(row, query=True) for row in queries]
    rankable = np.stack([v for v in query_vectors if v is not None]) if any(
        v is not None for v in query_vectors
    ) else np.empty((0, extractor.dimension))
    prototypes, labels, score_matrices = _score_matrices(examples, support, rankable)
    outputs = {}
    for method, matrix in score_matrices.items():
        scores_by_query = iter(matrix)
        rows = []
        historical = set() if args.model == "mobilenet" and method == "mean" else None
        for query, vector in zip(queries, query_vectors, strict=True):
            row = {"id": query.id, "group": query.group, "expected": query.label}
            if vector is None:
                row.update(candidate=None, runner_up=None, similarity=None, margin=None,
                           genuine_gap=None)
            else:
                row.update(_rank(labels, next(scores_by_query), query.label))
                if historical is not None:
                    result = recognize(prototypes, vector, min_similarity=.30, min_margin=.08)
                    if result.label is not None:
                        historical.add(query.id)
            rows.append(row)
        outputs[method] = _evaluate(rows, args.unknown_budget, historical)
    return {
        "model": model, "weights_sha256": digest, "preprocessing": preprocessing,
        "embedding_dimension": extractor.dimension, "examples": len(examples),
        "queries": len(queries), "query_short_edge": args.query_short_edge,
        "unknown_budget": args.unknown_budget, "rankable": len(rankable),
        "labels": labels, "methods": outputs,
        "resources": {"load_ns": load_ns, "measured_embeddings": len(latencies),
                      "extract_cpu_ns": elapsed_cpu, "extract_p50_ns": int(np.median(latencies)),
                      "extract_p95_ns": int(np.percentile(latencies, 95)),
                      "peak_process_rss_bytes": peak_rss_bytes()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, type=Path)
    parser.add_argument("--model", required=True, choices=("mobilenet", "dinov2"))
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--unknown-budget", type=int, default=4)
    parser.add_argument("--query-short-edge", type=int)
    parser.add_argument("--dino-letterbox", action="store_true")
    args = parser.parse_args()
    if args.unknown_budget < 0:
        parser.error("--unknown-budget must be nonnegative")
    if args.query_short_edge is not None and not 16 <= args.query_short_edge <= 224:
        parser.error("--query-short-edge must be between 16 and 224")
    if args.dino_letterbox and args.model != "dinov2":
        parser.error("--dino-letterbox is only valid for DINOv2")
    print(json.dumps(_run(args), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
