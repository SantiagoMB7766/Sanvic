"""Offline comparison of multibottle links with separately adjudicated references.

No inference, media, identity certificate, physical events or runtime. The
custodian freezes the schedule, proposal batches and references independently
of the candidate's links. Missing output is never a confirmed negative.
"""

from collections.abc import Iterable
from dataclasses import dataclass, fields
from typing import Literal

from .offline_multi_bottle import (
    MAX_BOTTLES, MAX_DETECTIONS, MAX_SEEDS, BottleFrame, BottleLink, Box,
)
from .temporal import MAX_NS, ObservationRef

MAX_FRAMES = 4096
MAX_TRIALS = 4096
MAX_TOTAL_FRAMES = 32768
_STATES = ("visible_proposal", "visible_no_proposal", "absent", "unknown")
_LOSS = frozenset(("lost", "gap", "unknown_scene", "no_candidate",
                   "ambiguous_assignment", "duplicate_detection",
                   "motion_inconsistent", "motion_clock_uncertain"))


@dataclass(frozen=True, slots=True)
class Proposal:
    index: int
    box: Box


@dataclass(frozen=True, slots=True)
class SeedReference:
    """Visible with adjudicated index, visible with no proposal, absent or unknown."""

    state: Literal["visible", "absent", "unknown"]
    proposal_index: int | None = None


@dataclass(frozen=True, slots=True)
class ReferenceFrame:
    ref: ObservationRef
    proposals: tuple[Proposal, ...]
    seeds: tuple[SeedReference, ...]


@dataclass(frozen=True, slots=True)
class AssociationPlan:
    group: str
    initial: ObservationRef
    grid_size: tuple[int, int]
    seed_count: int
    expected_ns: tuple[int, ...]
    reference: tuple[ReferenceFrame, ...]


@dataclass(frozen=True, slots=True)
class Outcomes:
    correct_links: int = 0
    wrong_links: int = 0
    unjudged_links: int = 0
    abstained: int = 0
    missing: int = 0

    @property
    def total(self) -> int:
        return (self.correct_links + self.wrong_links + self.unjudged_links
                + self.abstained + self.missing)


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


@dataclass(frozen=True, slots=True)
class AssociationReport:
    visible_proposal: Outcomes
    visible_no_proposal: Outcomes
    absent: Outcomes
    unknown: Outcomes
    scheduled_frames: int
    missing_frames: int

    @property
    def positive_slots(self) -> int:
        return self.visible_proposal.total + self.visible_no_proposal.total

    @property
    def correct_links(self) -> int:
        return self.visible_proposal.correct_links

    @property
    def false_links(self) -> int:
        return (self.visible_proposal.wrong_links + self.visible_no_proposal.wrong_links
                + self.absent.wrong_links)

    @property
    def positive_misses(self) -> int:
        return self.positive_slots - self.correct_links

    @property
    def link_precision(self) -> float | None:
        return _ratio(self.correct_links, self.correct_links + self.false_links)

    @property
    def end_to_end_recall(self) -> float | None:
        return _ratio(self.correct_links, self.positive_slots)

    @property
    def proposal_conditioned_recall(self) -> float | None:
        return _ratio(self.correct_links, self.visible_proposal.total)

    @property
    def output_coverage(self) -> float | None:
        return _ratio(self.scheduled_frames - self.missing_frames, self.scheduled_frames)


@dataclass(frozen=True, slots=True)
class AssociationTrial:
    plan: AssociationPlan
    predictions: Iterable[BottleFrame]


def _index(value: object) -> bool:
    return type(value) is int and 0 <= value < MAX_DETECTIONS


def _box_valid(box: object, grid: tuple[int, int]) -> bool:
    if type(box) is not tuple or len(box) != 4:
        return False
    w, h = grid
    return (all(type(v) in (int, float) and 0 <= v <= cap
                for v, cap in zip(box, (w, h, w, h)))
            and box[2]-box[0] >= 1 and box[3]-box[1] >= 1)


def _validate(plan: AssociationPlan) -> None:
    if (type(plan) is not AssociationPlan or type(plan.group) is not str
            or not 1 <= len(plan.group) <= 128 or type(plan.initial) is not ObservationRef
            or type(plan.grid_size) is not tuple or len(plan.grid_size) != 2
            or any(type(v) is not int or not 1 <= v <= 16384 for v in plan.grid_size)
            or type(plan.seed_count) is not int or not 1 <= plan.seed_count <= MAX_SEEDS
            or type(plan.expected_ns) is not tuple or not 1 <= len(plan.expected_ns) <= MAX_FRAMES
            or any(type(t) is not int or not 0 <= t <= MAX_NS for t in plan.expected_ns)
            or plan.expected_ns[0] < plan.initial.timestamp_ns
            or any(a > b for a, b in zip(plan.expected_ns, plan.expected_ns[1:]))
            or plan.initial.frame_index + len(plan.expected_ns) > MAX_NS
            or type(plan.reference) is not tuple or len(plan.reference) != len(plan.expected_ns)):
        raise ValueError("Invalid association evaluation plan")
    for offset, frame in enumerate(plan.reference, 1):
        if (type(frame) is not ReferenceFrame or type(frame.ref) is not ObservationRef
                or frame.ref.session_id != plan.initial.session_id
                or frame.ref.frame_index != plan.initial.frame_index + offset
                or frame.ref.timestamp_ns != plan.expected_ns[offset-1]
                or type(frame.proposals) is not tuple or len(frame.proposals) > MAX_BOTTLES
                or type(frame.seeds) is not tuple or len(frame.seeds) != plan.seed_count):
            raise ValueError("Reference differs from the frozen schedule")
        known = set()
        last = -1
        for proposal in frame.proposals:
            if (type(proposal) is not Proposal or not _index(proposal.index)
                    or proposal.index <= last or not _box_valid(proposal.box, plan.grid_size)):
                raise ValueError("Invalid frozen proposal batch")
            known.add(proposal.index)
            last = proposal.index
        assigned = set()
        for seed in frame.seeds:
            if (type(seed) is not SeedReference or type(seed.state) is not str
                    or seed.state not in ("visible", "absent", "unknown")):
                raise ValueError("Invalid seed reference")
            index = seed.proposal_index
            if index is not None:
                if (seed.state != "visible" or not _index(index)
                        or index not in known or index in assigned):
                    raise ValueError("Invalid adjudicated proposal")
                assigned.add(index)


def _links(frame: ReferenceFrame, prediction: BottleFrame) -> tuple[int | None, ...]:
    if (type(prediction) is not BottleFrame or type(prediction.ref) is not ObservationRef
            or prediction.ref != frame.ref or type(prediction.links) is not tuple
            or len(prediction.links) != len(frame.seeds)
            or type(prediction.unused) is not tuple or type(prediction.duplicates) is not tuple):
        raise ValueError("Prediction differs from reference frame")
    proposals = {p.index: p.box for p in frame.proposals}
    used = set()
    indices = []
    for i, link in enumerate(prediction.links):
        if (type(link) is not BottleLink or type(link.seed) is not int or link.seed != i
                or type(link.reason) is not str):
            raise ValueError("Invalid link ordering")
        index = link.detection_index
        if index is None:
            if link.box is not None or link.reason not in _LOSS:
                raise ValueError("Invalid abstention")
        elif (not _index(index) or index not in proposals or index in used
              or link.reason != "visual_candidate" or type(link.box) is not tuple
              or len(link.box) != 4 or any(type(v) not in (int, float) for v in link.box)
              or link.box != proposals[index]):
            raise ValueError("Invalid or duplicated link")
        else:
            used.add(index)
        indices.append(index)
    if (any(not _index(i) for i in prediction.unused)
            or prediction.unused != tuple(i for i in proposals if i not in used)
            or any(not _index(i) or i not in proposals or i in used for i in prediction.duplicates)
            or prediction.duplicates != tuple(sorted(set(prediction.duplicates)))):
        raise ValueError("Invalid proposal accounting")
    return tuple(indices)


def _category(seed: SeedReference) -> int:
    if seed.state == "visible":
        return 0 if seed.proposal_index is not None else 1
    return 2 if seed.state == "absent" else 3


def _evaluate(plan: AssociationPlan, predictions: Iterable[BottleFrame]) -> AssociationReport:
    counts = [[0] * 5 for _ in _STATES]
    missing_frames = 0
    source = iter(predictions)
    sentinel = object()
    try:
        current = next(source, sentinel)
        for frame in plan.reference:
            if current is not sentinel:
                if (type(current) is not BottleFrame or type(current.ref) is not ObservationRef
                        or current.ref.session_id != frame.ref.session_id
                        or current.ref.frame_index < frame.ref.frame_index
                        or current.ref.frame_index > plan.reference[-1].ref.frame_index):
                    raise ValueError("Unexpected or unordered prediction")
            if current is sentinel or current.ref.frame_index > frame.ref.frame_index:
                missing_frames += 1
                for seed in frame.seeds:
                    counts[_category(seed)][4] += 1
                continue
            links = _links(frame, current)
            for seed, index in zip(frame.seeds, links):
                category = _category(seed)
                outcome = (3 if index is None else 2 if category == 3 else
                           0 if category == 0 and index == seed.proposal_index else 1)
                counts[category][outcome] += 1
            current = next(source, sentinel)
        if current is not sentinel:
            raise ValueError("Unexpected trailing prediction")
    finally:
        close = getattr(source, "close", None)
        if callable(close):
            close()
    return AssociationReport(*(Outcomes(*row) for row in counts),
                             len(plan.reference), missing_frames)


def evaluate_associations(plan: AssociationPlan, predictions: Iterable[BottleFrame]) -> AssociationReport:
    """Validate all reference rows before reading candidate output, then stream once."""
    _validate(plan)
    return _evaluate(plan, predictions)


def _combine(a: AssociationReport, b: AssociationReport) -> AssociationReport:
    rows = (Outcomes(*(getattr(getattr(a, name), f.name) + getattr(getattr(b, name), f.name)
                       for f in fields(Outcomes))) for name in _STATES)
    return AssociationReport(*rows, a.scheduled_frames+b.scheduled_frames,
                             a.missing_frames+b.missing_frames)


def evaluate_association_trials(trials: tuple[AssociationTrial, ...]
                                ) -> tuple[AssociationReport, dict[str, AssociationReport]]:
    """Pool integer counts by independent declared group, not by mean of ratios."""
    if type(trials) is not tuple or not 1 <= len(trials) <= MAX_TRIALS:
        raise ValueError("Expected bounded association trials")
    sessions = set()
    frames = 0
    for trial in trials:
        if type(trial) is not AssociationTrial:
            raise ValueError("Invalid association trial")
        _validate(trial.plan)
        session = trial.plan.initial.session_id
        frames += len(trial.plan.reference)
        if session in sessions or frames > MAX_TOTAL_FRAMES:
            raise ValueError("Repeated session or evaluation too large")
        sessions.add(session)
    total = AssociationReport(*(Outcomes() for _ in _STATES), 0, 0)
    groups: dict[str, AssociationReport] = {}
    for trial in trials:
        report = _evaluate(trial.plan, trial.predictions)
        total = _combine(total, report)
        group = trial.plan.group
        groups[group] = _combine(groups[group], report) if group in groups else report
    return total, groups
