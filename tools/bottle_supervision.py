"""Offline supervision for a binary Bottle classifier on frozen TRAIN proposals.

The caller supplies authorized, adjudicated examples, including any exclusions.
This module reads no files and does not infer a review state from predictions.
"""

from collections import Counter
from dataclasses import dataclass
from typing import Literal

from sanvic.object_evaluation import Box, ObjectBox, box_iou


@dataclass(frozen=True, slots=True)
class TrainingFrame:
    """One view; integer keys identify the view and its family within this fit."""

    view: int
    family: int
    partition: str
    coverage: Literal["partial", "exhaustive", "absent"]
    bottles: tuple[ObjectBox, ...]
    ignored: tuple[Box, ...]
    proposals: tuple[Box, ...]


@dataclass(frozen=True, slots=True)
class Target:
    """A positive carries its zero-based index in the frame's bottles."""

    kind: Literal["positive", "negative", "excluded", "ambiguous", "unreviewed"]
    index: int | None
    weight: float


def _validate(frames: tuple[TrainingFrame, ...]) -> None:
    if type(frames) is not tuple or not 1 <= len(frames) <= 4096:
        raise ValueError("Expected a bounded tuple of TRAIN views")
    seen = set()
    proposals = comparisons = 0
    for frame in frames:
        if type(frame) is not TrainingFrame or not all(
            type(key) is int and 0 <= key < 2**63 for key in (frame.view, frame.family)
        ):
            raise ValueError("Expected numeric TRAIN keys")
        if frame.view in seen or type(frame.partition) is not str or frame.partition != "train":
            raise ValueError("Expected distinct TRAIN views")
        seen.add(frame.view)
        if (type(frame.bottles) is not tuple or type(frame.ignored) is not tuple
                or type(frame.proposals) is not tuple or len(frame.proposals) > 8400
                or len(frame.bottles) + len(frame.ignored) > 500):
            raise ValueError("Invalid or oversized view")
        proposals += len(frame.proposals)
        comparisons += len(frame.proposals) * (len(frame.bottles) + len(frame.ignored))
        if proposals > 262_144 or comparisons > 16_800_000:
            raise ValueError("Batch exceeds supervision budget")
        if type(frame.coverage) is not str or frame.coverage not in (
            "partial", "exhaustive", "absent",
        ):
            raise ValueError("Unreviewed views cannot enter training")
        if frame.coverage == "absent":
            if frame.bottles or frame.ignored:
                raise ValueError("Absence requires a fully reviewed view")
        elif not frame.bottles or (frame.coverage == "exhaustive" and frame.ignored):
            raise ValueError("Inconsistent Bottle coverage")
        if any(type(r) is not ObjectBox or r.class_id != 39 or type(r.box) is not Box
               for r in frame.bottles) or len(set(frame.bottles)) != len(frame.bottles):
            raise ValueError("Expected unique Bottle 39 references")
        if any(type(box) is not Box for box in frame.ignored + frame.proposals):
            raise ValueError("Expected normalized boxes")


def _intersects(a: Box, b: Box) -> bool:
    # A positive-area intersection can have IoU rounded to zero.
    return a.x1 < b.x2 and b.x1 < a.x2 and a.y1 < b.y2 and b.y1 < a.y2


def _target(frame: TrainingFrame, proposal: Box) -> Target:
    if any(_intersects(proposal, region) for region in frame.ignored):
        return Target("excluded", None, 0.0)
    index = None
    for i, reference in enumerate(frame.bottles):
        if _intersects(proposal, reference.box):
            if index is not None or box_iou(proposal, reference.box) < 0.5:
                return Target("ambiguous", None, 0.0)
            index = i
    if index is not None:
        return Target("positive", index, 0.0)
    if frame.coverage == "partial":
        return Target("unreviewed", None, 0.0)
    return Target("negative", None, 0.0)


def supervise(frames: tuple[TrainingFrame, ...]) -> tuple[tuple[Target, ...], ...]:
    """Return one target per proposal in input order, including all zero weights.

    Divide half the total mass per sign, then equally among contributing
    families, views within a family, and represented bottles within a view.
    A missing sign leaves its half unused. Never renormalize by mini-batch.
    """
    _validate(frames)
    raw = [tuple(_target(frame, p) for p in frame.proposals) for frame in frames]
    signs = ("positive", "negative")
    views: Counter[tuple[str, int]] = Counter()
    for frame, rows in zip(frames, raw, strict=True):
        for kind in {row.kind for row in rows}:
            if kind in signs:
                views[kind, frame.family] += 1
    families = Counter(kind for kind, _ in views)
    result = []
    for frame, rows in zip(frames, raw, strict=True):
        counts = Counter(row.index for row in rows if row.kind in signs)
        represented = len(counts) - int(None in counts)
        weighted = []
        for row in rows:
            if row.kind not in signs:
                weighted.append(row)
                continue
            groups = represented if row.kind == "positive" else 1
            divisor = (families[row.kind] * views[row.kind, frame.family]
                       * groups * counts[row.index])
            weighted.append(Target(row.kind, row.index, 0.5 / divisor))
        result.append(tuple(weighted))
    return tuple(result)
