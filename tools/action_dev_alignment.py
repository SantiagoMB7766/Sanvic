"""Offline comparison of already approved TRAIN/DEV metadata and DEV trials.

The caller supplies independently pinned digests and trusted local paths.
Recomputation checks prepared bytes, not permissions or historical execution.
"""
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import re

import numpy as np

from sanvic.offline_action_dino_evaluation import _replay_rows, _same
from sanvic.offline_action_evaluation import (
    ActionTrial, ReferenceAction, _Coverage, evaluate_aligned_actions,
)
from sanvic.temporal import Interval
from tools import action_dino_lab as lab
from tools.action_dino_import import _plan, check_segment_lineage
from tools.dino_supervised_lab import _identity
from tools.recognition_lab import _set_opencv


def _pinned_json(path: Path, expected: str, limit: int):
    if (type(expected) is not str or not re.fullmatch("[0-9a-f]{64}", expected)
            or path.is_symlink() or not path.is_file()):
        raise ValueError("Invalid manifest or digest")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or sha256(raw).hexdigest() != expected:
        raise ValueError("Manifest budget or digest mismatch")
    return json.loads(raw, object_pairs_hook=lab._unique)


def _read(path: Path, expected: str) -> list[dict]:
    rows = _pinned_json(path, expected, 8_000_000)
    if (type(rows) is not list or not 1 <= len(rows) <= 64
            or any(type(row) is not dict or row.get("split") not in ("train", "dev")
                   for row in rows)):
        raise ValueError("Expected a dedicated TRAIN/DEV manifest")
    return rows


def _dev_scope(source: Path, prepared: Path, source_sha: str, prepared_sha: str) -> dict:
    rows = _read(source, source_sha)
    clips = _read(prepared, prepared_sha)
    plans = [_plan(row, source.parent)[0] for row in rows]
    lab.inspect_clips(plans, before_decode=True)
    lab.inspect_clips(clips)
    check_segment_lineage(rows)
    if len({row["sha256"] for row in rows}) != len(rows):
        raise ValueError("Repeated source video")
    by_clip = {clip["clip"]: clip for clip in clips}
    if set(by_clip) != {plan["clip"] for plan in plans}:
        raise ValueError("Different clip sets")
    scope = {}
    for plan in plans:
        clip = by_clip[plan["clip"]]
        for frame, actual in zip(plan["frames"], clip["frames"], strict=True):
            if frame["status"] == actual["status"] == "ok":
                frame["sha256"] = actual["sha256"]
        if plan != clip:
            raise ValueError("Source and prepared timeline differ")
        if clip["split"] == "train":
            continue
        session = clip["session"]
        if session in scope:
            raise ValueError("Multiple DEV clips require a reconciled session clock")
        duration = int(clip["duration"])
        # _plan downgrades unsupported edges. Never extend the final sample to EOF.
        cells = tuple(Interval(int(a["pts"]), int(b["pts"]))
                      for a, b in pairwise(clip["frames"]) if b["edge"] == "covered")
        scope[session] = clip, _Coverage(cells, duration)
    if not scope:
        raise ValueError("No DEV sessions")
    return scope


def _check_coverage(observed: tuple[Interval, ...], coverage: _Coverage) -> None:
    if any(not coverage.contains(s.start_ns, s.end_ns) for s in observed):
        raise ValueError("Observation outside source coverage")


def _checked(trials: Iterable[ActionTrial], scope: dict) -> Iterable[ActionTrial]:
    missing = set(scope)
    for trial in trials:
        if type(trial) is not ActionTrial or trial.session not in missing:
            raise ValueError("Unexpected or repeated DEV session")
        missing.remove(trial.session)
        clip, coverage = scope[trial.session]
        if trial.group != clip["group"] or trial.duration_ns != int(clip["duration"]):
            raise ValueError("Different group or clock")
        _check_coverage(trial.observed, coverage)
        yield trial
    if missing:
        raise ValueError("Missing DEV session")


def evaluate_dev_actions(
    source: Path, prepared: Path, *, source_sha: str, prepared_sha: str,
    methods: Mapping[str, tuple[str, str, Iterable[ActionTrial]]],
) -> dict:
    """Match each method's declared input.json and clips.json digests to the pins."""
    scope = _dev_scope(source, prepared, source_sha, prepared_sha)
    streams = {}
    for name, (original, batch, trials) in methods.items():
        if (type(original) is not str or type(batch) is not str
                or original != source_sha or batch != prepared_sha):
            raise ValueError("Method refers to another batch or input")
        streams[name] = _checked(trials, scope)
    return evaluate_aligned_actions(streams)


def _recomputer(root: Path, head_path: Path, weights: Path, head_sha: str, manifest: str):
    """Build a process-local verifier for the producer's fixed DEV recipe."""
    export = _pinned_json(head_path, head_sha, 256_000)
    if type(export) is not dict or "head" not in export:
        raise ValueError("Missing DEV head")
    values = export.pop("head")
    shape = (lab.WINDOW * lab.DinoV2Embedding.dimension + 1, 3)
    if (type(values) is not list or len(values) != shape[0]
            or any(type(row) is not list or len(row) != shape[1]
                   or any(type(x) is not float for x in row) for row in values)):
        raise ValueError("Invalid DEV coefficients")
    head = np.asarray(values, dtype=np.float64)
    if not np.isfinite(head).all():
        raise ValueError("Nonfinite DEV coefficients")
    profile = {k: str(v) if k.endswith("_ns") else v for k, v in asdict(lab.PROFILE).items()}
    _same(export, dict(backbone=_identity(), manifest=manifest, profile=profile,
                       code=sha256(Path(lab.__file__).read_bytes()).hexdigest()))
    _set_opencv()
    model = lab.DinoV2Embedding(weights, letterbox=True)
    cache = OrderedDict()

    def extract(frame):
        key = frame["sha256"], frame["height"], frame["width"]
        path = root / (key[0] + ".bgr")
        if path.is_symlink() or not path.is_file():
            raise ValueError("Expected local BGR file")
        # Recheck the bytes on every occurrence, even for cached embeddings.
        pixels = lab._pixels(root, frame)
        if key in cache:
            cache.move_to_end(key)
        else:
            cache[key] = model.extract(pixels)
            if len(cache) > 16:
                cache.popitem(last=False)
        return cache[key]

    def recompute(clip):
        return lab.predict(clip, extract, head)

    return recompute


def replay_dev_trials(
    source: Path, prepared: Path, predictions: Path, *,
    source_sha: str, prepared_sha: str, predictions_sha: str, head_sha: str,
    load_references: Callable[[], Mapping[str, tuple[tuple[Interval, ...], tuple[ReferenceAction, ...]]]],
    head_path: Path | None = None, weights: Path | None = None,
) -> tuple[ActionTrial, ...]:
    """Replay separately pinned DEV scores before requesting independent references.

    Authenticate the pins together. Supplying both paths also requires exact
    reproduction from DEV pixels. Neither mode proves historical execution.
    """
    scope = _dev_scope(source, prepared, source_sha, prepared_sha)
    export = _pinned_json(predictions, predictions_sha, 32_000_000)
    if (type(export) is not dict or set(export) != {"model", "predictions"}
            or type(head_sha) is not str or not re.fullmatch("[0-9a-f]{64}", head_sha)
            or export["model"] != head_sha):
        raise ValueError("Invalid DEV export or model digest")
    rows = export["predictions"]
    if type(rows) is not dict or set(rows) != {clip["clip"] for clip, _ in scope.values()}:
        raise ValueError("Different DEV clip sets")

    if (head_path is None) != (weights is None):
        raise ValueError("Supply both head and weights for recomputation")
    recompute = None
    if head_path is not None and weights is not None:
        recompute = _recomputer(prepared.parent, head_path, weights, head_sha, prepared_sha)
    verified = {}
    for session, (clip, coverage) in scope.items():
        # The producer's training targets are never an evaluation reference.
        frames = [{k: v for k, v in frame.items() if k != "target"} for frame in clip["frames"]]
        inputs = dict(clip, frames=frames)
        recorded = rows.pop(clip["clip"])
        observed, predicted, _ = _replay_rows(inputs, recorded)
        if recompute is not None:
            _same(recorded, recompute(inputs))
        _check_coverage(observed, coverage)
        verified[session] = observed, predicted

    del recompute
    references = load_references()
    if references.keys() != verified.keys():
        raise ValueError("Different DEV reference sessions")
    trials = []
    for session, (observed, predicted) in verified.items():
        clip, _ = scope[session]
        reviewed, reference = references[session]
        if type(reference) is not tuple or any(
            type(r) is not ReferenceAction or r.label not in (0, 1) for r in reference
        ):
            raise ValueError("Expected lift/place references")
        trials.append(ActionTrial(session, clip["group"], int(clip["duration"]),
                                  reviewed, observed, reference, predicted))
    return tuple(trials)
