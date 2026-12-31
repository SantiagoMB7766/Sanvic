"""Diagnostic temporal evaluation of explicit seeds on one original clock.

External reference windows and their evaluable coverage must be frozen before
examining predictions. Time pooled across seeds is object-time, not camera-time.
This module checks accounting and provenance links, not physical truth.
"""

from collections.abc import Iterable
from dataclasses import dataclass, fields, replace

from .offline_crossing import CrossingDecision
from .offline_crossing_evaluation import Emission, Metrics, Span, Trial, evaluate_trial
from .offline_multi_bottle import MAX_DETECTIONS, MAX_SEEDS, BottleFrame, BottleLink
from .offline_multi_crossing import MultiCrossingFrame, SeedCrossing
from .temporal import MAX_NS, Interval, ObservationRef

MAX_FRAMES = 4096
_LOSS = frozenset(("lost", "gap", "unknown_scene", "no_candidate",
                   "ambiguous_assignment", "duplicate_detection"))
_GEOMETRY = frozenset(("externally_supported", "geometry_missing",
                       "geometry_disagrees", "geometry_discontinuous"))


@dataclass(frozen=True, slots=True)
class MultiCrossingPlan:
    initial: ObservationRef
    expected_ns: tuple[int, ...]
    max_gap_ns: int
    # One complete, independently annotated window per seed, in seed order.
    # Its coverage is reference coverage, never produced by the candidate.
    windows: tuple[Trial, ...]


@dataclass(frozen=True, slots=True)
class SeedAssessment:
    seed: int
    metrics: Metrics
    scheduled_slots: int
    missing_slots: int
    supported_slots: int
    abstentions: int
    unsupported_nonabstentions: int
    broken_brackets: int
    reference_evaluable_ns: int
    support_ns: int


@dataclass(frozen=True, slots=True)
class MultiCrossingAssessment:
    session: str
    group: str
    camera_scheduled_ns: int
    scheduled_frames: int
    missing_frames: int
    seeds: tuple[SeedAssessment, ...]
    total: Metrics

    @property
    def output_coverage(self) -> float:
        return (self.scheduled_frames - self.missing_frames) / self.scheduled_frames


def _validate(plan: MultiCrossingPlan, tolerance_ns: int) -> None:
    if (type(plan) is not MultiCrossingPlan or type(plan.initial) is not ObservationRef
            or type(plan.expected_ns) is not tuple or not 1 <= len(plan.expected_ns) <= MAX_FRAMES
            or type(plan.max_gap_ns) is not int or not 1 <= plan.max_gap_ns <= MAX_NS
            or type(tolerance_ns) is not int or not 0 <= tolerance_ns <= MAX_NS
            or any(type(t) is not int or not 0 <= t <= MAX_NS for t in plan.expected_ns)
            or plan.expected_ns[0] < plan.initial.timestamp_ns
            or any(a > b for a, b in zip(plan.expected_ns, plan.expected_ns[1:]))
            or plan.initial.frame_index + len(plan.expected_ns) > MAX_NS
            or type(plan.windows) is not tuple or not 1 <= len(plan.windows) <= MAX_SEEDS
            or any(type(w) is not Trial for w in plan.windows)):
        raise ValueError("Invalid temporal evaluation plan")
    first = plan.windows[0]
    for w in plan.windows:
        if (w.session != plan.initial.session_id or w.group != first.group
                or w.window != first.window or w.window.start_ns != plan.initial.timestamp_ns
                or plan.expected_ns[-1] >= w.window.end_ns or w.emissions
                or len(w.coverage) > MAX_FRAMES):
            raise ValueError("Expected complete unscored windows on the same original clock")


def _box_valid(box: object) -> bool:
    return (type(box) is tuple and len(box) == 4
            and all(type(v) in (int, float) and 0 <= v <= 16384 for v in box)
            and box[2]-box[0] >= 1 and box[3]-box[1] >= 1)


def _index(value: object) -> bool:
    return type(value) is int and 0 <= value < MAX_DETECTIONS


def _rows(frame: MultiCrossingFrame, size: int) -> tuple[SeedCrossing, ...]:
    if (type(frame) is not MultiCrossingFrame or type(frame.association) is not BottleFrame
            or type(frame.association.ref) is not ObservationRef
            or type(frame.association.links) is not tuple or len(frame.association.links) != size
            or type(frame.crossings) is not tuple or len(frame.crossings) != size):
        raise ValueError("Invalid multibottle prediction")
    used = set()
    for i, (link, row) in enumerate(zip(frame.association.links, frame.crossings, strict=True)):
        if (type(link) is not BottleLink or type(link.seed) is not int or link.seed != i
                or type(link.reason) is not str
                or type(row) is not SeedCrossing or type(row.seed) is not int or row.seed != i
                or type(row.support_status) is not str or type(row.decision) is not CrossingDecision):
            raise ValueError("Invalid prediction seed ordering")
        if link.detection_index is None:
            if link.box is not None or link.reason not in _LOSS or row.support_status != link.reason:
                raise ValueError("Invalid missing association")
        else:
            if (not _index(link.detection_index) or link.detection_index in used
                    or not _box_valid(link.box) or link.reason != "visual_candidate"
                    or row.support_status not in _GEOMETRY):
                raise ValueError("Invalid or duplicated association")
            used.add(link.detection_index)
    return frame.crossings


def _emission(decision: CrossingDecision, offset: int, plan: MultiCrossingPlan
              ) -> tuple[Emission, int] | None:
    if (type(decision.kind) is not str or decision.kind not in ("observation", "abstain", "event")
            or type(decision.reason) is not str or not decision.reason
            or type(decision.evidence_frame_indexes) is not tuple):
        raise ValueError("Invalid crossing decision")
    if decision.kind != "event":
        if (decision.interval is not None or decision.direction is not None
                or decision.evidence_frame_indexes):
            raise ValueError("Unexpected event evidence")
        return None
    ids = decision.evidence_frame_indexes
    if (len(ids) != 3 or any(type(i) is not int for i in ids)
            or type(decision.interval) is not Interval
            or decision.reason != "observed_crossing_candidate"):
        raise ValueError("Invalid crossing evidence")
    a, j, k = (i-plan.initial.frame_index-1 for i in ids)
    if not 0 <= a < j < k == offset:
        raise ValueError("Event differs from scheduled frame indexes")
    times = plan.expected_ns
    if (not times[a] < times[j] < times[k]
            or decision.interval.start_ns != times[a] or decision.interval.end_ns != times[k]):
        raise ValueError("Event differs from scheduled timestamps")
    return Emission(times[a], times[k], decision.direction), a


def _append_span(spans: list[Span], start: int, end: int) -> None:
    # Union of supported sample pairs. The right sample itself is included.
    # Frame-index continuity is checked separately for every event.
    if spans and start <= spans[-1].end_ns:
        spans[-1] = Span(spans[-1].start_ns, max(spans[-1].end_ns, end))
    else:
        spans.append(Span(start, end))


def _intersection(left: tuple[Span, ...], right: list[Span]) -> tuple[Span, ...]:
    i = j = 0
    result = []
    while i < len(left) and j < len(right):
        a, b = left[i], right[j]
        lo, hi = max(a.start_ns, b.start_ns), min(a.end_ns, b.end_ns)
        if lo < hi:
            _append_span(result, lo, hi)
        if a.end_ns <= b.end_ns:
            i += 1
        else:
            j += 1
    return tuple(result)


class _Seed:
    def __init__(self) -> None:
        self.run_start: int | None = None
        self.last: int | None = None
        self.spans: list[Span] = []
        self.emissions: list[Emission] = []
        self.supported = self.abstentions = self.unsupported = self.broken = 0

    def missing(self) -> None:
        self.run_start = self.last = None

    def add(self, row: SeedCrossing, offset: int, plan: MultiCrossingPlan) -> None:
        event = _emission(row.decision, offset, plan)
        times = plan.expected_ns
        if row.support_status == "externally_supported":
            self.supported += 1
            if (self.last is not None and self.last == offset-1
                    and 0 < times[offset]-times[self.last] <= plan.max_gap_ns):
                _append_span(self.spans, times[self.last], times[offset]+1)
            else:
                self.run_start = offset
            self.last = offset
        else:
            self.missing()
            if row.decision.kind != "abstain":
                self.unsupported += 1
        self.abstentions += int(row.decision.kind == "abstain")
        if event is not None:
            emission, anchor = event
            if self.run_start is not None and self.run_start <= anchor:
                self.emissions.append(emission)
            else:
                # A structurally valid but unsupported event still counts.
                self.broken += 1

    def finish(self, seed: int, plan: MultiCrossingPlan, missing: int,
               tolerance_ns: int) -> SeedAssessment:
        window = plan.windows[seed]
        scored = replace(window, coverage=_intersection(window.coverage, self.spans),
                         emissions=tuple(self.emissions))
        metric = evaluate_trial(scored, tolerance_ns=tolerance_ns)
        ambiguous = window.label == "ambiguous"
        metric = replace(metric, mandatory_violations=metric.mandatory_violations+self.broken,
                         fp_known=metric.fp_known+(0 if ambiguous else self.broken),
                         ambiguous_emissions=metric.ambiguous_emissions+(self.broken if ambiguous else 0),
                         negative_fp=metric.negative_fp+(self.broken if window.label == "negative" else 0))
        return SeedAssessment(seed, metric, len(plan.expected_ns), missing, self.supported,
                              self.abstentions, self.unsupported, self.broken,
                              sum(s.duration_ns for s in window.coverage),
                              sum(s.duration_ns for s in self.spans))


def _pool(rows: tuple[SeedAssessment, ...]) -> Metrics:
    return Metrics(**{f.name: tuple(d for row in rows for d in row.metrics.delay_upper_ns)
                      if f.name == "delay_upper_ns" else sum(getattr(row.metrics, f.name) for row in rows)
                      for f in fields(Metrics)})


def evaluate_multi_crossing(plan: MultiCrossingPlan, predictions: Iterable[MultiCrossingFrame],
                            *, tolerance_ns: int) -> MultiCrossingAssessment:
    """Left join a complete agenda against sparse ordered output; never drop a seed.

    Corrupt frame or evidence binding is an error. A well-formed emission on a
    broken support chain is an FP/mandatory violation, not a match. Reference
    coverage is intersected with observed support; unobserved tails stay absent.
    """
    _validate(plan, tolerance_ns)
    states = tuple(_Seed() for _ in plan.windows)
    missing = 0
    source = iter(predictions)
    sentinel = object()
    try:
        current = next(source, sentinel)
        for offset, timestamp in enumerate(plan.expected_ns):
            index = plan.initial.frame_index+offset+1
            if current is not sentinel:
                if (type(current) is not MultiCrossingFrame or type(current.association) is not BottleFrame
                        or type(current.association.ref) is not ObservationRef
                        or current.association.ref.session_id != plan.initial.session_id
                        or not index <= current.association.ref.frame_index
                        <= plan.initial.frame_index+len(plan.expected_ns)):
                    raise ValueError("Unexpected or unordered prediction")
            if current is sentinel or current.association.ref.frame_index > index:
                missing += 1
                for state in states:
                    state.missing()
                continue
            if current.association.ref.timestamp_ns != timestamp:
                raise ValueError("Prediction differs from scheduled timestamp")
            for state, row in zip(states, _rows(current, len(states)), strict=True):
                state.add(row, offset, plan)
            current = next(source, sentinel)
        if current is not sentinel:
            raise ValueError("Unexpected trailing prediction")
    finally:
        close = getattr(source, "close", None)
        if callable(close):
            close()
    rows = tuple(state.finish(i, plan, missing, tolerance_ns) for i, state in enumerate(states))
    first = plan.windows[0]
    return MultiCrossingAssessment(plan.initial.session_id, first.group, first.window.duration_ns,
                                   len(plan.expected_ns), missing, rows, _pool(rows))

MAX_TRIALS = 4096
MAX_TOTAL_FRAMES = 32768
MAX_TOTAL_SLOTS = 262144
MAX_TOTAL_REFERENCE_SPANS = 262144


@dataclass(frozen=True, slots=True)
class MultiCrossingTrial:
    plan: MultiCrossingPlan
    predictions: Iterable[MultiCrossingFrame]


@dataclass(frozen=True, slots=True)
class GroupAssessment:
    sessions: int
    camera_scheduled_ns: int
    scheduled_frames: int
    missing_frames: int
    scheduled_slots: int
    missing_slots: int
    supported_slots: int
    abstentions: int
    unsupported_nonabstentions: int
    broken_brackets: int
    reference_evaluable_object_ns: int
    support_object_ns: int
    metrics: Metrics

    @property
    def output_coverage(self) -> float:
        return (self.scheduled_frames - self.missing_frames) / self.scheduled_frames


@dataclass(frozen=True, slots=True)
class MultiCrossingBatchAssessment:
    sessions: tuple[MultiCrossingAssessment, ...]
    total: GroupAssessment
    by_group: dict[str, GroupAssessment]


def _summarize(reports: tuple[MultiCrossingAssessment, ...]) -> GroupAssessment:
    rows = tuple(seed for report in reports for seed in report.seeds)
    return GroupAssessment(
        sessions=len(reports),
        camera_scheduled_ns=sum(r.camera_scheduled_ns for r in reports),
        scheduled_frames=sum(r.scheduled_frames for r in reports),
        missing_frames=sum(r.missing_frames for r in reports),
        scheduled_slots=sum(r.scheduled_slots for r in rows),
        missing_slots=sum(r.missing_slots for r in rows),
        supported_slots=sum(r.supported_slots for r in rows),
        abstentions=sum(r.abstentions for r in rows),
        unsupported_nonabstentions=sum(r.unsupported_nonabstentions for r in rows),
        broken_brackets=sum(r.broken_brackets for r in rows),
        reference_evaluable_object_ns=sum(r.reference_evaluable_ns for r in rows),
        support_object_ns=sum(r.support_ns for r in rows),
        metrics=_pool(rows),
    )


def evaluate_multi_crossing_sessions(
    trials: tuple[MultiCrossingTrial, ...], *, tolerance_ns: int,
) -> MultiCrossingBatchAssessment:
    """Pool declared groups without counting seeds as independent recordings.

    Validate every complete plan, uniqueness and aggregate bounds before
    reading any predictions. A session with no predictions still contributes
    every planned seed and its scheduled camera/object exposure. Group names
    and reference independence remain external claims.
    """
    if type(trials) is not tuple or not 1 <= len(trials) <= MAX_TRIALS:
        raise ValueError("Expected bounded temporal trials")
    seen = set()
    frames = slots = reference_spans = 0
    for trial in trials:
        if type(trial) is not MultiCrossingTrial:
            raise ValueError("Invalid temporal trial")
        _validate(trial.plan, tolerance_ns)
        plan = trial.plan
        session = plan.initial.session_id
        frames += len(plan.expected_ns)
        slots += len(plan.expected_ns)*len(plan.windows)
        reference_spans += sum(len(w.coverage) for w in plan.windows)
        if session in seen or frames > MAX_TOTAL_FRAMES or slots > MAX_TOTAL_SLOTS or (
            reference_spans > MAX_TOTAL_REFERENCE_SPANS
        ):
            raise ValueError("Repeated session or evaluation too large")
        seen.add(session)
    reports = tuple(evaluate_multi_crossing(t.plan, t.predictions, tolerance_ns=tolerance_ns)
                    for t in trials)
    groups: dict[str, list[MultiCrossingAssessment]] = {}
    for report in reports:
        groups.setdefault(report.group, []).append(report)
    return MultiCrossingBatchAssessment(
        reports, _summarize(reports),
        {group: _summarize(tuple(items)) for group, items in groups.items()},
    )
