"""Fit and compare local classifier heads on frozen DINOv2-Small embeddings."""

import argparse
import csv
import hashlib
import io
import json
import os
import platform
import time
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from sanvic.object_prototypes import ObjectPrototypes
from sanvic.offline_object_recognition import InsufficientDetail, InvalidCrop
from sanvic.resources import peak_rss_bytes
from tools.dinov2_lab import MODEL_ID, MODEL_SHA256, DinoV2Embedding
from tools.recognition_lab import _decode_image, _read_local, _set_opencv

_DIM = DinoV2Embedding.dimension
_LIMIT = 64 * 1024**2
_IMAGE_LIMIT = 8 * 1024**2
_PARTITIONS = ("train", "validation", "development")
_GROUPS = ("group", "instance", "session", "provenance")
_METHODS = ("prototype", "linear", "mlp")
_REJECTION = ("max", "margin", "cosine", "combined")
_BUDGETS = (0, 10, 20)
_FIXED = (0.49145429360033016, 0.15954938658274787)
_SETTINGS = dict(epochs=200, patience=20, lr=0.01, weight_decay=0.02, dropout=0.2,
                 hidden=64, batch="full", class_weight="inverse_frequency", threads=1)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _identity() -> dict:
    from importlib.metadata import version

    import cv2

    return dict(model=MODEL_ID, weights_sha256=MODEL_SHA256, dimension=_DIM,
                preprocessing="letterbox224", output="CLS float64 L2 unit",
                opencv=cv2.__version__, numpy=np.__version__, torch=version("torch"),
                transformers=version("transformers"), safetensors=version("safetensors"))


def _partition(rows: list[dict]) -> None:
    seen = {key: {} for key in (*_GROUPS, "image_sha256")}
    ids = set()
    if not 0 < len(rows) <= 2048:
        raise ValueError("expected 1–2048 admitted rows")
    for row in rows:
        if row["partition"] not in _PARTITIONS:
            raise ValueError("only train, validation and development may be admitted")
        if not all(row[key] for key in ("id", "label", "source", *_GROUPS, "image_sha256")):
            raise ValueError("empty reference or grouping field")
        if row["id"] in ids:
            raise ValueError("duplicate reference ID")
        ids.add(row["id"])
        if row["label"] == "unknown" and row["partition"] == "train":
            raise ValueError("unknown distractors must stay out of training")
        for key, partitions in seen.items():
            value = row[key]
            if partitions.setdefault(value, row["partition"]) != row["partition"]:
                raise ValueError(f"{key} crosses partitions")
    if len(seen["image_sha256"]) != len(rows):
        raise ValueError("duplicate crop bytes")


def _embedding(value: object) -> np.ndarray:
    vector = np.asarray(value, dtype=np.float64)
    if (vector.shape != (_DIM,) or not np.isfinite(vector).all()
            or abs(np.linalg.norm(vector) - 1) > 1e-8):
        raise ValueError("expected finite unit DINOv2 embedding")
    return vector


def _json(path: Path) -> dict:
    return json.loads(_read_local(path, _LIMIT))


def _write(path: Path, data: dict) -> None:
    raw = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
    if len(raw) >= _LIMIT:
        raise ValueError("artifact exceeds the local JSON budget")
    # Publish a complete private file without replacing an earlier result.
    with NamedTemporaryFile(dir=path.parent) as output:
        output.write(raw + b"\n")
        output.flush()
        os.link(output.name, path)


def prepare(manifest: Path, weights: Path, reuse: Path | None) -> dict:
    raw_manifest = _read_local(manifest, 2 * 1024**2)
    reader = csv.DictReader(io.StringIO(raw_manifest.decode("utf-8"), newline=""))
    fields = {"id", "partition", "label", "source", "review", "path", *_GROUPS}
    if reader.fieldnames is None or set(reader.fieldnames) != fields or len(reader.fieldnames) != len(fields):
        raise ValueError("unexpected manifest columns")
    rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("invalid manifest row width")
    pending = 0
    admitted = []
    paths = {}
    for row in rows:
        if row["partition"] not in _PARTITIONS:
            raise ValueError("input must contain only train, validation or development")
        if row["review"] == "pending":
            pending += 1
            continue
        if row["review"] != "reviewed":
            raise ValueError("invalid review state")
        path = manifest.parent / row.pop("path")
        paths[row["id"]] = path
        row["image_sha256"] = _sha(_read_local(path, _IMAGE_LIMIT))
        admitted.append(row)
    _partition(admitted)
    _set_opencv()
    identity = _identity()
    cached = {}
    if reuse is not None:
        previous = _json(reuse)
        if previous["format"] != "dino-supervised-features-1" or previous["extractor"] != identity:
            raise ValueError("incompatible feature cache identity")
        _partition(previous["rows"])
        cached = {row["image_sha256"]: _embedding(row["vector"]).tolist()
                  for row in previous["rows"] if row["vector"] is not None}
    extractor = None
    reused = 0
    for row in admitted:
        digest = row["image_sha256"]
        if digest in cached:
            row["vector"] = cached[digest]
            reused += 1
            continue
        image = _read_local(paths[row["id"]], _IMAGE_LIMIT)
        if _sha(image) != digest:
            raise ValueError("crop changed during preparation")
        if extractor is None:
            extractor = DinoV2Embedding(weights, letterbox=True)
        try:
            row["vector"] = extractor.extract(_decode_image(image)).tolist()
        except (InvalidCrop, InsufficientDetail):
            row["vector"] = None
    return dict(format="dino-supervised-features-1", extractor=identity, rows=admitted,
                manifest_sha256=_sha(raw_manifest), pending=pending, reused=reused)


def _fit(method: str, train_x: np.ndarray, train_y: list[int], val_x: np.ndarray,
         val_y: list[int], classes: int, seed: int) -> tuple[list, dict]:
    import torch
    from torch import nn

    torch.manual_seed(seed)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    hidden = _SETTINGS["hidden"]
    model = (nn.Sequential(nn.Linear(_DIM, classes)) if method == "linear" else
             nn.Sequential(nn.Linear(_DIM, hidden), nn.GELU(),
                           nn.Dropout(_SETTINGS["dropout"]), nn.Linear(hidden, classes)))
    optimizer = torch.optim.AdamW(model.parameters(), lr=_SETTINGS["lr"],
                                  weight_decay=_SETTINGS["weight_decay"])
    x, y = torch.tensor(train_x), torch.tensor(train_y)
    vx, vy = torch.tensor(val_x), torch.tensor(val_y)
    counts = torch.bincount(y, minlength=classes).float()
    loss = nn.CrossEntropyLoss(weight=counts.reciprocal())
    # Ignore classes absent from validation in the macro-average.
    val_counts = torch.bincount(vy, minlength=classes).float().clamp_min(1)
    val_loss = nn.CrossEntropyLoss(weight=val_counts.reciprocal())
    best_loss, best_epoch, layers = float("inf"), 0, []
    start, cpu = time.perf_counter(), time.process_time()
    for epoch in range(1, _SETTINGS["epochs"] + 1):
        model.train()
        optimizer.zero_grad()
        loss(model(x), y).backward()
        optimizer.step()
        model.eval()
        with torch.inference_mode():
            score = float(val_loss(model(vx), vy))
        if score < best_loss - 1e-6:
            best_loss, best_epoch = score, epoch
            layers = [dict(weight=layer.weight.detach().tolist(), bias=layer.bias.detach().tolist())
                      for layer in model if isinstance(layer, nn.Linear)]
        if epoch - best_epoch >= _SETTINGS["patience"]:
            break
    if not layers:
        raise ValueError("training did not produce finite validation loss")
    return layers, dict(best_epoch=best_epoch, epochs_run=epoch, validation_loss=best_loss,
                        wall_s=time.perf_counter() - start, cpu_s=time.process_time() - cpu)


def _scores(x: np.ndarray, labels: list[str], centers: np.ndarray, method: str,
            layers: list) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    cosine = x @ centers.T
    scores = cosine
    if method != "prototype":
        import torch

        scores = x
        shapes = [(_DIM, len(labels))] if method == "linear" else [
            (_DIM, _SETTINGS["hidden"]), (_SETTINGS["hidden"], len(labels))]
        for index, (layer, (inputs, outputs)) in enumerate(zip(layers, shapes, strict=True)):
            weight = np.asarray(layer["weight"], dtype=np.float32)
            bias = np.asarray(layer["bias"], dtype=np.float32)
            if (weight.shape != (outputs, inputs) or bias.shape != (outputs,)
                    or not np.isfinite(weight).all() or not np.isfinite(bias).all()):
                raise ValueError("invalid classifier parameters")
            scores = scores @ weight.T + bias
            if index < len(layers) - 1:
                scores = torch.nn.functional.gelu(torch.from_numpy(scores)).numpy()
        scores = np.exp(scores - scores.max(axis=1, keepdims=True))
        scores /= scores.sum(axis=1, keepdims=True)
    order = np.argsort(-scores, axis=1, kind="stable")[:, :2]
    best, second = np.take_along_axis(scores, order, axis=1).T
    support = np.take_along_axis(cosine, order[:, :1], axis=1)[:, 0]
    margin = best - second
    scaled_margin = margin / 2 if method == "prototype" else margin
    return order[:, 0], dict(max=best, margin=margin, cosine=support,
                              combined=scaled_margin * ((1 + support) / 2))


def _counts(rows: list[dict], candidates: list[str | None], accepted: list[bool]) -> dict:
    result = Counter(dict(top1=0, correct=0, wrong_class=0, false_acceptance=0,
                          correct_abstention=0, incorrect_abstention=0, known=0, unknown=0))
    for row, candidate, accept in zip(rows, candidates, accepted, strict=True):
        label = row["label"]
        if label == "unknown":
            result["unknown"] += 1
            result["false_acceptance" if accept else "correct_abstention"] += 1
        else:
            result["known"] += 1
            result["top1"] += int(label == candidate)
            outcome = ("correct" if label == candidate else "wrong_class") if accept else "incorrect_abstention"
            result[outcome] += 1
    count = result["correct"] + result["wrong_class"] + result["false_acceptance"]
    return dict(result, accepted=count, coverage=count / len(rows) if rows else None,
                accepted_precision=result["correct"] / count if count else None)


def _report(rows: list[dict], candidates: list[str | None], accepted: list[bool]) -> dict:
    confusion: dict[str, Counter] = defaultdict(Counter)
    top1_confusion: dict[str, Counter] = defaultdict(Counter)
    dimensions: dict[str, dict[str, list]] = {
        key: defaultdict(list) for key in ("label", "group", "source")
    }
    for row, candidate, accept in zip(rows, candidates, accepted, strict=True):
        confusion[row["label"]][candidate if accept else "(abstained)"] += 1
        top1_confusion[row["label"]][candidate or "(unrankable)"] += 1
        for key, groups in dimensions.items():
            groups[row[key]].append((row, candidate, accept))
    return dict(overall=_counts(rows, candidates, accepted), confusion=dict(confusion),
                top1_confusion=dict(top1_confusion),
                **{f"by_{key}": {name: _counts(*zip(*items, strict=True))
                                 for name, items in groups.items()}
                   for key, groups in dimensions.items()})


def _cut(rows: list[dict], scores: list[float | None], percent: int) -> float | None:
    unknown = [(score, row["group"]) for row, score in zip(rows, scores, strict=True)
               if row["label"] == "unknown" and score is not None]
    if len(unknown) < 10 or len({group for _, group in unknown}) < 5:
        return None
    # Only admissible unknown scores can change the false-acceptance budget.
    # With strict >, choose the loosest boundary satisfying it, including ties.
    return sorted((score for score, _ in unknown), reverse=True)[len(unknown) * percent // 100]


def _decision(scores: list[float | None], cut: float) -> list[bool]:
    return [score is not None and score > cut for score in scores]


def _queries(rows: list[dict], labels: list[str], centers: np.ndarray, method: str,
             layers: list, repeats: int = 1) -> tuple[list, dict, float | None]:
    indices = [i for i, row in enumerate(rows) if row["vector"] is not None]
    candidates = [None] * len(rows)
    scores = {rule: [None] * len(rows) for rule in _REJECTION}
    if not indices:
        return candidates, scores, None
    matrix = np.stack([_embedding(rows[i]["vector"]) for i in indices])
    dtype = np.float64 if method == "prototype" else np.float32
    matrix, center_input = matrix.astype(dtype), centers.astype(dtype)
    start = time.perf_counter_ns()
    for _ in range(repeats):
        best, values = _scores(matrix, labels, center_input, method, layers)
    timing = (time.perf_counter_ns() - start) / (repeats * len(indices))
    for index, (i, label_index) in enumerate(zip(indices, best, strict=True)):
        candidates[i] = labels[label_index]
        for rule in _REJECTION:
            scores[rule][i] = float(values[rule][index])
    return candidates, scores, timing


def train(data: dict, seed: int) -> dict:
    if data["format"] != "dino-supervised-features-1":
        raise ValueError("unsupported features")
    _partition(data["rows"])
    partitions = {key: [row for row in data["rows"] if row["partition"] == key]
                  for key in _PARTITIONS}
    training = [row for row in partitions["train"] if row["vector"] is not None]
    labels = sorted({row["label"] for row in training})
    if len(labels) < 2:
        raise ValueError("training requires at least two rankable classes")
    validation = [row for row in partitions["validation"]
                  if row["label"] in labels and row["vector"] is not None]
    if len({row["label"] for row in validation}) < 2:
        raise ValueError("early stopping requires two known validation classes")
    lookup = {label: index for index, label in enumerate(labels)}
    tx = np.stack([_embedding(row["vector"]) for row in training]).astype(np.float32)
    ty = [lookup[row["label"]] for row in training]
    vx = np.stack([_embedding(row["vector"]) for row in validation]).astype(np.float32)
    vy = [lookup[row["label"]] for row in validation]
    start, cpu = time.perf_counter(), time.process_time()
    prototypes = ObjectPrototypes(_DIM, max_examples=2048)
    for row in training:
        prototypes.add(row["label"], _embedding(row["vector"]))
    sums = prototypes.sums()
    centers = np.asarray([sums[label] for label in labels])
    norms = np.linalg.norm(centers, axis=1, keepdims=True)
    if np.any(norms <= 1e-12):
        raise ValueError("degenerate training prototype")
    centers /= norms
    heads = {"prototype": dict(layers=[], timing=dict(wall_s=time.perf_counter() - start,
                                                       cpu_s=time.process_time() - cpu))}
    for method in ("linear", "mlp"):
        layers, timing = _fit(method, tx, ty, vx, vy, len(labels), seed)
        heads[method] = dict(layers=layers, timing=timing)
    for method, head in heads.items():
        head["reports"], head["cutoffs"] = {}, {}
        for key in ("validation", "development", "train"):
            rows = partitions[key]
            candidates, scores, timing = _queries(rows, labels, centers, method, head["layers"], 21)
            report = dict(rankable=sum(c is not None for c in candidates), batch_inference_ns_per_crop=timing,
                          all_rankable=_report(rows, candidates, [c is not None for c in candidates]))
            if method == "prototype":
                report["historical_fixed"] = _report(rows, candidates, [
                    a and b for a, b in zip(_decision(scores["cosine"], _FIXED[0]),
                                            _decision(scores["margin"], _FIXED[1]), strict=True)])
            for rule in _REJECTION:
                for budget in _BUDGETS:
                    name = f"{rule}_{budget}"
                    if key == "validation":
                        head["cutoffs"][name] = _cut(rows, scores[rule], budget)
                    cut = head["cutoffs"][name]
                    if cut is not None:
                        report[name] = _report(rows, candidates, _decision(scores[rule], cut))
            head["reports"][key] = report
    return dict(format="dino-supervised-heads-1", extractor=data["extractor"],
                manifest_sha256=data["manifest_sha256"], seed=seed, settings=_SETTINGS,
                labels=labels, centers=centers.tolist(), heads=heads,
                train_examples=prototypes.counts(), peak_rss_bytes=peak_rss_bytes(),
                host=dict(system=platform.system(), machine=platform.machine(),
                          python=platform.python_version(), numpy=np.__version__),
                partitions={key: dict(rows=len(rows), groups=len({r["group"] for r in rows}),
                                      sources=dict(Counter(r["source"] for r in rows)),
                                      unseen_labels=sorted({r["label"] for r in rows} - set(labels) - {"unknown"}))
                            for key, rows in partitions.items()})


def infer(artifact: dict, weights: Path, image: Path, method: str, policy: str) -> dict:
    _set_opencv()
    if artifact["format"] != "dino-supervised-heads-1" or artifact["extractor"] != _identity():
        raise ValueError("incompatible artifact or extractor")
    labels = artifact["labels"]
    if len(labels) < 2 or labels != sorted(set(labels)):
        raise ValueError("invalid class order")
    centers = np.stack([_embedding(vector) for vector in artifact["centers"]])
    if len(centers) != len(labels):
        raise ValueError("inconsistent prototype count")
    head = artifact["heads"][method]
    rule, _, _ = policy.partition("_")
    cut = head["cutoffs"].get(policy)
    if cut is None or rule not in _REJECTION or not np.isfinite(cut):
        raise ValueError("policy has no finite validation cutoff")
    extractor = DinoV2Embedding(weights, letterbox=True)
    try:
        vector = extractor.extract(_decode_image(_read_local(image, _IMAGE_LIMIT)))
    except (InvalidCrop, InsufficientDetail):
        return dict(label=None, candidate=None, reason="insufficient_crop")
    dtype = np.float64 if method == "prototype" else np.float32
    best, scores = _scores(vector[None].astype(dtype), labels, centers.astype(dtype), method, head["layers"])
    candidate = labels[best[0]]
    accepted = bool(scores[rule][0] > cut)
    return dict(label=candidate if accepted else None, candidate=candidate,
                scores={key: float(value[0]) for key, value in scores.items()},
                policy=policy, cutoff=cut)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--manifest", type=Path, required=True)
    prep.add_argument("--weights", type=Path, required=True)
    prep.add_argument("--reuse", type=Path)
    prep.add_argument("--output", type=Path, required=True)
    fit = commands.add_parser("train")
    fit.add_argument("--features", type=Path, required=True)
    fit.add_argument("--seed", type=int, default=20261211)
    fit.add_argument("--output", type=Path, required=True)
    predict = commands.add_parser("infer")
    predict.add_argument("--artifact", type=Path, required=True)
    predict.add_argument("--weights", type=Path, required=True)
    predict.add_argument("--image", type=Path, required=True)
    predict.add_argument("--method", choices=_METHODS, required=True)
    predict.add_argument("--policy", choices=[f"{rule}_{b}" for rule in _REJECTION for b in _BUDGETS],
                         required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            _write(args.output, prepare(args.manifest, args.weights, args.reuse))
        elif args.command == "train":
            data = _read_local(args.features, _LIMIT)
            result = train(json.loads(data), args.seed)
            _write(args.output, dict(result, features_sha256=_sha(data)))
        else:
            print(json.dumps(infer(_json(args.artifact), args.weights, args.image, args.method, args.policy),
                             allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, ImportError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
