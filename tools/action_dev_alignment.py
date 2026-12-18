"""Offline comparison of already approved TRAIN/DEV metadata and DEV trials.

The caller supplies independently pinned digests and trusted local paths.
This check does not authenticate permissions, media bytes or model execution.
"""
from collections.abc import Iterable, Mapping
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import re

from sanvic.offline_action_evaluation import ActionTrial, _Coverage, evaluate_aligned_actions
from sanvic.temporal import Interval
from tools.action_dino_import import _plan, check_segment_lineage
from tools.action_dino_lab import _unique, inspect_clips


def _read(path: Path, expected: str) -> list[dict]:
    if (type(expected) is not str or not re.fullmatch("[0-9a-f]{64}", expected)
            or path.is_symlink() or not path.is_file()):
        raise ValueError("Invalid manifest or digest")
    with path.open("rb") as stream:
        raw = stream.read(8_000_001)
    if len(raw) > 8_000_000 or sha256(raw).hexdigest() != expected:
        raise ValueError("Manifest budget or digest mismatch")
    rows = json.loads(raw, object_pairs_hook=_unique)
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
        scope[session] = clip["group"], duration, _Coverage(cells, duration)
    if not scope:
        raise ValueError("No DEV sessions")
    return scope


def _checked(trials: Iterable[ActionTrial], scope: dict) -> Iterable[ActionTrial]:
    missing = set(scope)
    for trial in trials:
        if type(trial) is not ActionTrial or trial.session not in missing:
            raise ValueError("Unexpected or repeated DEV session")
        missing.remove(trial.session)
        group, duration, coverage = scope[trial.session]
        if trial.group != group or trial.duration_ns != duration:
            raise ValueError("Different group or clock")
        if any(not coverage.contains(s.start_ns, s.end_ns) for s in trial.observed):
            raise ValueError("Observation outside source coverage")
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
