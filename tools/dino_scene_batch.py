"""Replay a small development-only photo batch with a separate detector export."""

import argparse
import hashlib
import io
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.detection import COCO_LABELS, MODEL_SHA256, DetectionSettings, YoloXDetector
from sanvic.evaluation import _maximum_matching
from sanvic.object_dataset import FrameReader, PredictionWriter, new_output
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction, box_iou
from sanvic.offline_object_recognition import InsufficientDetail, InvalidCrop
from sanvic.predict_image_corpus import _objects
from sanvic.recognition_catalog import DINOV2_SHA256, RecognitionCatalog
from sanvic.resources import peak_rss_bytes
from tools.dino_scene_lab import _annotate, _classify, _MAX_EDGE, _MAX_FILE, _write_annotation
from tools.recognition_lab import (
    _add_thresholds, _catalog_extractor, _check_thresholds, _decode_image, _ImageExtractor,
    _read_local, _set_opencv,
)


@dataclass(frozen=True)
class Reference:
    box: Box
    label: str | None
    coco: tuple[str, ...] | None


@dataclass(frozen=True)
class Scene:
    image: Path
    sha256: str
    group: str
    review: str
    references: tuple[Reference, ...]


def _reference(row: dict) -> Reference:
    if not isinstance(row, dict) or set(row) != {"box", "label", "coco"}:
        raise ValueError("expected box, label and coco per reference")
    box, label, coco = row["box"], row["label"], row["coco"]
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("expected normalized xyxy reference")
    if label is not None and (not isinstance(label, str)
                              or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", label)):
        raise ValueError("invalid catalog label")
    if coco is not None and (not isinstance(coco, list) or not coco
                             or any(value not in COCO_LABELS for value in coco)):
        raise ValueError("expected COCO labels or null for non-comparable classes")
    return Reference(Box(*box), label, tuple(coco) if coco else None)


def _scenes(path: Path) -> list[Scene]:
    manifest = json.loads(_read_local(path, 1024**2))
    if not isinstance(manifest, dict) or set(manifest) != {"partition", "scenes"}:
        raise ValueError("expected a development manifest")
    rows = manifest["scenes"]
    if manifest["partition"] != "development" or not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise ValueError("expected 1–64 development photos")
    scenes = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"image", "sha256", "group", "review", "references"}:
            raise ValueError("invalid scene fields")
        image, digest, group = row["image"], row["sha256"], row["group"]
        refs, review = row["references"], row["review"]
        if not isinstance(image, str) or Path(image).suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            raise ValueError("expected a local JPG/PNG image")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or digest in seen:
            raise ValueError("expected a distinct image SHA-256 per scene")
        if not isinstance(group, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", group):
            raise ValueError("invalid scene group")
        if (review not in ("pending", "provisional", "independent") or not isinstance(refs, list)
                or len(refs) > 256 or (review == "pending" and refs)):
            raise ValueError("invalid review status or reference list")
        scenes.append(Scene(path.parent / image, digest, group, review, tuple(map(_reference, refs))))
        seen.add(digest)
    return scenes


def _frame(scene: Scene) -> np.ndarray:
    data = _read_local(scene.image, _MAX_FILE)
    if hashlib.sha256(data).hexdigest() != scene.sha256:
        raise ValueError("image differs from the development manifest")
    frame = _decode_image(data)
    height, width = frame.shape[:2]
    if max(height, width) > _MAX_EDGE or height * width > 16_000_000:
        raise ValueError("image exceeds scene pixel budget")
    return frame


def _matching(refs: tuple[Reference, ...], boxes: tuple[ObjectPrediction, ...]) -> dict[int, int]:
    adjacency = []
    for ref in refs:
        overlaps = [(box_iou(ref.box, item.object.box), i) for i, item in enumerate(boxes)]
        adjacency.append([i for iou, i in sorted(overlaps, key=lambda match: (-match[0], match[1]))
                          if iou >= .5])
    return _maximum_matching(adjacency)


def _score(scene: Scene, pairs: dict[int, int], rows: list[dict], labels: set[str]) -> dict:
    if scene.review == "pending":
        return {"counts": {"unreviewed_proposals": len(rows)}, "pairs": []}
    counts = Counter(references=len(scene.references), localized=len(pairs),
                     missed=len(scene.references) - len(pairs))
    matches = []
    for ref_index, box_index in pairs.items():
        ref, result = scene.references[ref_index], rows[box_index]
        coco = result["detector"]["label"]
        known = ref.label in labels
        detector_correct = None if ref.coco is None else coco in ref.coco
        counts["detector_uncomparable" if detector_correct is None
               else "detector_correct" if detector_correct else "detector_wrong"] += 1
        status, label = result["status"], result["label"]
        if status == "accepted":
            correct = known and label == ref.label
            counts["dino_correct" if correct else "dino_wrong_class" if known else "false_acceptance"] += 1
            if correct and detector_correct is False:
                counts["corrected_class"] += 1
            if not correct and detector_correct is True:
                counts["worsened_class"] += 1
        elif status in ("unknown", "ambiguous"):
            counts["incorrect_abstention" if known else "correct_abstention"] += 1
            if detector_correct is True:
                counts["detector_correct_then_abstained"] += 1
        else:
            counts[status] += 1
        matches.append({"reference": ref_index, "expected": ref.label, "proposal": box_index,
                        "iou": box_iou(ref.box, Box(*result["detector"]["normalized_xyxy"])),
                        "detector_correct": detector_correct, "catalog_contains_label": known})
    assigned = set(pairs.values())
    counts["unmatched_proposals"] = len(rows) - len(assigned)
    counts["unmatched_acceptances_unadjudicated"] = sum(
        row["status"] == "accepted" for i, row in enumerate(rows) if i not in assigned
    )
    return {"counts": dict(counts), "pairs": matches,
            "not_localized": [i for i in range(len(scene.references)) if i not in pairs]}


class _CropEmbedding:
    """Share one extraction (or its failure) across catalogs for a fixed box."""

    def __init__(self, extractor: _ImageExtractor) -> None:
        self.extractor = extractor
        self.dimension = extractor.dimension
        self.vector: np.ndarray | None = None
        self.error: Exception | None = None
        self.wall_ns = self.cpu_ns = 0

    def extract(self, crop: np.ndarray) -> np.ndarray:
        if self.error is not None:
            raise self.error
        if self.vector is None:
            wall, cpu = perf_counter_ns(), process_time_ns()
            try:
                self.vector = self.extractor.extract(crop)
            except (InvalidCrop, InsufficientDetail, ValueError, RuntimeError, cv2.error) as error:
                self.error = error
                raise
            finally:
                self.wall_ns = perf_counter_ns() - wall
                self.cpu_ns = process_time_ns() - cpu
        return self.vector


def _export_metadata(scenes: list[Scene]) -> dict:
    return {"model": "yolox-s", "model_sha256": MODEL_SHA256,
            "scene_sha256": [scene.sha256 for scene in scenes]}


def _export(scenes: list[Scene], weights: Path, output: Path) -> dict:
    settings = DetectionSettings()
    start, cpu = perf_counter_ns(), process_time_ns()
    detector = YoloXDetector(weights, settings)
    load = perf_counter_ns() - start
    load_cpu = process_time_ns() - cpu
    forward_wall = forward_cpu = proposals = 0
    with new_output(output) as handle:
        writer = PredictionWriter(handle, "scene", _export_metadata(scenes),
                                  score_floor=settings.score_threshold)
        for index, scene in enumerate(scenes):
            frame = _frame(scene)
            wall_before, cpu_before = perf_counter_ns(), process_time_ns()
            rows = _objects(detector, frame, settings)
            forward_wall += perf_counter_ns() - wall_before
            forward_cpu += process_time_ns() - cpu_before
            proposals += len(rows)
            writer.write(index, tuple(ObjectPrediction(
                ObjectBox(row["class_id"], Box(*row["box"])), row["score"],
            ) for row in rows))
        writer.finish()
    return {"frames": len(scenes), "proposals": proposals, "model_load_ns": load,
            "model_load_cpu_ns": load_cpu,
            "detection_ns": forward_wall, "detection_cpu_ns": forward_cpu,
            "wall_ns": perf_counter_ns() - start, "cpu_ns": process_time_ns() - cpu,
            "peak_rss_bytes": peak_rss_bytes()}


def _replay(scenes: list[Scene], args: argparse.Namespace) -> tuple[dict, bool]:
    start, cpu = perf_counter_ns(), process_time_ns()
    payload = _read_local(args.predictions, _MAX_FILE)
    reader = FrameReader(io.BytesIO(payload), "predictions", max_boxes=50)
    predictions = list(reader)
    if [row.key for row in predictions] != [("scene", i) for i in range(len(scenes))]:
        raise ValueError("detector export must cover precisely the batch order, including empty frames")
    header = json.loads(payload.split(b"\n", 1)[0])
    if header.get("metadata") != _export_metadata(scenes):
        raise ValueError("detector export does not describe the same ordered image bytes")
    if args.annotated_dir is not None:
        # Refuse to mix a rerun with existing annotations. A partial failure
        # leaves its files intact; retry in another directory.
        args.annotated_dir.mkdir(mode=0o700)
    catalogs = [RecognitionCatalog(path, extractor="dinov2-small").load() for path in args.catalog]
    supports = [catalog.prototypes.counts() for catalog in catalogs]
    before_model, before_model_cpu = perf_counter_ns(), process_time_ns()
    extractor = _catalog_extractor(args.weights, dino=True) if any(row.predicted for row in predictions) else None
    load = perf_counter_ns() - before_model if extractor is not None else None
    load_cpu = process_time_ns() - before_model_cpu if extractor is not None else None
    frames = []
    extract_wall = extract_cpu = 0
    failed = False
    for index, (scene, row) in enumerate(zip(scenes, predictions, strict=True)):
        frame = _frame(scene)
        per_catalog: list[list[dict]] = [[] for _ in catalogs]
        for box_index, box in enumerate(row.predicted):
            assert extractor is not None
            embedding = _CropEmbedding(extractor)
            for catalog, results in zip(catalogs, per_catalog, strict=True):
                result = _classify(box_index, box, frame, embedding, catalog.prototypes,
                                   min_similarity=args.min_similarity, min_margin=args.min_margin)
                # Cache access is not extraction. The report charges each forward once.
                result.pop("extract_ns")
                results.append(result)
                failed |= result["status"] == "error"
            extract_wall += embedding.wall_ns
            extract_cpu += embedding.cpu_ns
        pairs = _matching(scene.references, row.predicted)
        reports = []
        for variant, (rows, support) in enumerate(zip(per_catalog, supports, strict=True)):
            if args.annotated_dir is not None:
                _write_annotation(args.annotated_dir / f"scene-{index:02d}-catalog-{variant}.png",
                                  _annotate(frame, rows))
            reports.append({"detections": rows, "statuses": dict(Counter(row["status"] for row in rows)),
                            **_score(scene, pairs, rows, set(support))})
        frames.append({"frame": index, "image_sha256": scene.sha256, "group": scene.group,
                       "review": scene.review, "width": frame.shape[1], "height": frame.shape[0],
                       "references": [{"box": (ref.box.x1, ref.box.y1, ref.box.x2, ref.box.y2),
                                       "label": ref.label, "coco": ref.coco}
                                      for ref in scene.references],
                       "catalogs": reports})
    return {
        "predictions_sha256": reader.sha256, "score_floor": reader.score_floor, "matching_iou": .5,
        "min_similarity": args.min_similarity, "min_margin": args.min_margin, "catalog_support": supports,
        "catalog_revisions": [catalog.revision for catalog in catalogs], "model_sha256": DINOV2_SHA256,
        "frames": frames, "model_load_ns": load, "model_load_cpu_ns": load_cpu,
        "shared_extract_ns": extract_wall,
        "shared_extract_cpu_ns": extract_cpu, "wall_ns": perf_counter_ns() - start,
        "cpu_ns": process_time_ns() - cpu, "peak_rss_bytes": peak_rss_bytes(),
    }, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    detect = commands.add_parser("detect")
    replay = commands.add_parser("replay")
    for command in (detect, replay):
        command.add_argument("manifest", type=Path)
        command.add_argument("predictions", type=Path)
        command.add_argument("--weights", type=Path, required=True)
    replay.add_argument("--catalog", type=Path, action="append", required=True)
    replay.add_argument("--annotated-dir", type=Path)
    _add_thresholds(replay)
    args = parser.parse_args(argv)
    if args.command == "replay":
        _check_thresholds(replay, args)
        if len(args.catalog) > 4:
            replay.error("at most four catalogs")
    try:
        scenes = _scenes(args.manifest)
        _set_opencv()
        if args.command == "detect":
            report, failed = _export(scenes, args.weights, args.predictions), False
        else:
            report, failed = _replay(scenes, args)
    except (OSError, ValueError, RuntimeError, ImportError, cv2.error) as error:
        parser.error(str(error))
    print(json.dumps(report, allow_nan=False))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
