"""Offline comparison of already approved TRAIN/DEV metadata and DEV trials.

The caller supplies independently pinned digests and trusted local paths.
This check does not authenticate permissions, media bytes or model execution.
"""
from collections.abc import Callable, Iterable, Mapping
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import re

from sanvic.offline_action_dino_evaluation import _replay_rows
from sanvic.offline_action_evaluation import (
    ActionTrial, ReferenceAction, _Coverage, evaluate_aligned_actions,
)
from sanvic.temporal import Interval
from tools.action_dino_import import _plan, check_segment_lineage
from tools.action_dino_lab import _unique, inspect_clips


def _pinned_json(path: Path, expected: str, limit: int):
    if (type(expected) is not str or not re.fullmatch("[0-9a-f]{64}", expected)
            or path.is_symlink() or not path.is_file()):
        raise ValueError("Invalid manifest or digest")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or sha256(raw).hexdigest() != expected:
        raise ValueError("Manifest budget or digest mismatch")
    return json.loads(raw, object_pairs_hook=_unique)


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
    inspect_clips(plans, before_decode=True)
    inspect_clips(clips)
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


def replay_dev_trials(
    source: Path, prepared: Path, predictions: Path, *,
    source_sha: str, prepared_sha: str, predictions_sha: str, head_sha: str,
    load_references: Callable[[], Mapping[str, tuple[tuple[Interval, ...], tuple[ReferenceAction, ...]]]],
) -> tuple[ActionTrial, ...]:
    """Replay separately pinned DEV scores before requesting independent references.

    Pins must be authenticated together by the caller. This verifies consistency
    of per-PTS decisions with scores, not that any particular network ran.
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

    verified = {}
    for session, (clip, coverage) in scope.items():
        # The producer's training targets are never an evaluation reference.
        frames = [{k: v for k, v in frame.items() if k != "target"} for frame in clip["frames"]]
        observed, predicted, _ = _replay_rows(dict(clip, frames=frames), rows.pop(clip["clip"]))
        _check_coverage(observed, coverage)
        verified[session] = observed, predicted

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
