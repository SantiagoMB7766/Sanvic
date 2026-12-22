"""Offline evaluation of exclusive action streams, not incident adjudication."""
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import chain

from .temporal import Interval, MAX_NS


def _ns(value: int) -> bool:
    return type(value) is int and 0 <= value <= MAX_NS


def _label(value: int) -> bool:
    return type(value) is int and 0 <= value < 32


@dataclass(frozen=True, slots=True)
class ReferenceAction:
    label: int
    span: Interval

    def __post_init__(self) -> None:
        if not _label(self.label) or type(self.span) is not Interval:
            raise ValueError('Invalid reference action')


@dataclass(frozen=True, slots=True)
class PredictedAction:
    label: int
    span: Interval
    confirmation_ns: int

    def __post_init__(self) -> None:
        if (not _label(self.label) or type(self.span) is not Interval
                or not _ns(self.confirmation_ns)
                or not self.span.start_ns <= self.confirmation_ns <= self.span.end_ns):
            raise ValueError('Invalid prediction')


class _Coverage:
    def __init__(self, spans: tuple[Interval, ...], duration: int) -> None:
        if type(spans) is not tuple:
            raise ValueError('Expected coverage tuple')
        merged: list[Interval] = []
        for span in spans:
            if (type(span) is not Interval or span.end_ns > duration
                    or (merged and span.start_ns < merged[-1].end_ns)):
                raise ValueError('Invalid coverage order or bounds')
            if merged and span.start_ns == merged[-1].end_ns:
                merged[-1] = Interval(merged[-1].start_ns, span.end_ns)
            else:
                merged.append(span)
        self.spans = merged
        self.starts = [s.start_ns for s in merged]
        self.total = sum(s.duration_ns for s in merged)

    def contains(self, start: int, end: int, point: int | None = None) -> bool:
        i = bisect_right(self.starts, start) - 1
        return (i >= 0 and end <= self.spans[i].end_ns
                and (point is None or point < self.spans[i].end_ns))


def _intersection(a: _Coverage, b: _Coverage) -> int:
    i = j = total = 0
    while i < len(a.spans) and j < len(b.spans):
        x, y = a.spans[i], b.spans[j]
        total += max(0, min(x.end_ns, y.end_ns) - max(x.start_ns, y.start_ns))
        if x.end_ns <= y.end_ns:
            i += 1
        if y.end_ns <= x.end_ns:
            j += 1
    return total


def _ordered(items: tuple, kind: type, duration: int) -> None:
    if type(items) is not tuple:
        raise ValueError('Expected explicit action tuple')
    previous = 0
    for item in items:
        if (type(item) is not kind or item.span.start_ns < previous
                or item.span.end_ns > duration):
            raise ValueError('Actions overlap, are unordered, or outside session')
        previous = item.span.end_ns


@dataclass(frozen=True, slots=True)
class ActionTrial:
    session: str
    group: str
    duration_ns: int
    reviewed: tuple[Interval, ...]
    observed: tuple[Interval, ...]
    reference: tuple[ReferenceAction, ...]
    predicted: tuple[PredictedAction, ...]

    def __post_init__(self) -> None:
        if (any(type(s) is not str or not s for s in (self.session, self.group))
                or not _ns(self.duration_ns) or not self.duration_ns):
            raise ValueError('Invalid trial')
        reviewed = _Coverage(self.reviewed, self.duration_ns)
        _Coverage(self.observed, self.duration_ns)
        _ordered(self.reference, ReferenceAction, self.duration_ns)
        _ordered(self.predicted, PredictedAction, self.duration_ns)
        if any(not reviewed.contains(x.span.start_ns, x.span.end_ns) for x in self.reference):
            raise ValueError('Reference outside reviewed coverage')


@dataclass(frozen=True, slots=True)
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    unknown: int = 0
    duplicates: int = 0
    unsupported: int = 0
    delays_ns: tuple[int, ...] = ()

    @property
    def precision(self) -> float | None:
        n = self.tp + self.fp
        return self.tp / n if n else None

    @property
    def precision_lower(self) -> float | None:
        n = self.tp + self.fp + self.unknown
        return self.tp / n if n else None

    @property
    def recall(self) -> float | None:
        n = self.tp + self.fn
        return self.tp / n if n else None

    @property
    def f1(self) -> float | None:
        n = 2*self.tp + self.fp + self.fn
        return 2*self.tp / n if n else None

    def late_quantile_ns(self, percentile: int, *, include_missed: bool) -> int | None:
        if (type(percentile) is not int or not 1 <= percentile <= 100
                or type(include_missed) is not bool):
            raise ValueError('Invalid quantile')
        n = self.tp + (self.fn if include_missed else 0)
        rank = (percentile*n + 99)//100
        if not rank or rank > len(self.delays_ns):
            return None
        return sorted(max(0, d) for d in self.delays_ns)[rank-1]


@dataclass(slots=True)
class _CountAccumulator:
    """Keep counters per class instead of retaining one Counts per event."""

    tp: int = 0
    fp: int = 0
    fn: int = 0
    unknown: int = 0
    duplicates: int = 0
    unsupported: int = 0
    delays_ns: list[int] = field(default_factory=list)

    def add(self, count: Counts) -> None:
        self.tp += count.tp
        self.fp += count.fp
        self.fn += count.fn
        self.unknown += count.unknown
        self.duplicates += count.duplicates
        self.unsupported += count.unsupported
        self.delays_ns.extend(count.delays_ns)

    def finish(self) -> Counts:
        return Counts(self.tp, self.fp, self.fn, self.unknown, self.duplicates,
                      self.unsupported, tuple(self.delays_ns))


def _sum_counts(values: Iterable[Counts]) -> Counts:
    v = tuple(values)
    return Counts(sum(x.tp for x in v), sum(x.fp for x in v), sum(x.fn for x in v),
                  sum(x.unknown for x in v), sum(x.duplicates for x in v),
                  sum(x.unsupported for x in v), tuple(chain.from_iterable(x.delays_ns for x in v)))


@dataclass(frozen=True, slots=True)
class ActionReport:
    counts: Counts
    by_class: dict[int, Counts]
    transitions: Counts
    scheduled_ns: int
    reviewed_ns: int
    observed_ns: int
    reviewed_observed_ns: int

    @property
    def reviewed_coverage(self) -> float | None:
        return self.reviewed_observed_ns / self.reviewed_ns if self.reviewed_ns else None

    @property
    def observed_coverage(self) -> float:
        return self.observed_ns / self.scheduled_ns if self.scheduled_ns else 0.

    @property
    def false_confirmations_per_reviewed_hour(self) -> float | None:
        return self.counts.fp * 3_600_000_000_000 / self.reviewed_ns if self.reviewed_ns else None


def _match(reference: tuple[ReferenceAction, ...], predicted: tuple[PredictedAction, ...],
           eligible: list[bool], numerator: int, denominator: int) -> tuple[dict[int, int], set[int]]:
    """Enumerate all positive overlaps; earliest eligible edge gives max cardinality.

    Edges cannot cross for ordered disjoint intervals on both sides. A later
    matching edge can be replaced by the earliest edge without losing a pair.
    Integer cross products avoid floating-point IoU threshold errors.
    """
    i = j = 0
    matched: dict[int, int] = {}  # prediction -> reference
    used: set[int] = set()
    candidates: set[int] = set()
    while i < len(reference) and j < len(predicted):
        r, p = reference[i], predicted[j]
        a, b = r.span, p.span
        overlap = min(a.end_ns, b.end_ns) - max(a.start_ns, b.start_ns)
        if (overlap > 0 and eligible[j] and r.label == p.label
                and overlap*denominator >= (a.duration_ns+b.duration_ns-overlap)*numerator):
            candidates.add(j)
            if i not in used and j not in matched:
                matched[j] = i
                used.add(i)
        if a.end_ns <= b.end_ns:
            i += 1
        if b.end_ns <= a.end_ns:
            j += 1
    return matched, candidates


def _threshold(n: int, d: int, gap: int) -> None:
    if not (_ns(n) and _ns(d) and 0 < n <= d and _ns(gap)):
        raise ValueError('Invalid IoU or transition gap')


def evaluate_action_trial(trial: ActionTrial, *, iou_numerator: int = 1,
                          iou_denominator: int = 2, max_transition_gap_ns: int = 0) -> ActionReport:
    """Evaluate frozen references and explicit coverage, never derive truth from scores."""
    _threshold(iou_numerator, iou_denominator, max_transition_gap_ns)
    if type(trial) is not ActionTrial:
        raise ValueError('Expected ActionTrial')
    r, p = trial.reference, trial.predicted
    reviewed = _Coverage(trial.reviewed, trial.duration_ns)
    observed = _Coverage(trial.observed, trial.duration_ns)
    known = [reviewed.contains(x.span.start_ns, x.span.end_ns, x.confirmation_ns) for x in p]
    supported = [observed.contains(x.span.start_ns, x.span.end_ns, x.confirmation_ns) for x in p]
    matches, candidates = _match(r, p, [a and b for a,b in zip(known, supported)],
                                 iou_numerator, iou_denominator)
    used = set(matches.values())
    # Accumulate each prediction and reference exactly once, including omissions.
    rows: defaultdict[int, _CountAccumulator] = defaultdict(_CountAccumulator)
    for i, x in enumerate(r):
        if i not in used:
            rows[x.label].fn += 1
    for j, x in enumerate(p):
        metric = rows[x.label]
        if j in matches:
            metric.tp += 1
            metric.delays_ns.append(x.confirmation_ns-r[matches[j]].span.start_ns)
        else:
            metric.fp += int(known[j])
            metric.unknown += int(not known[j])
            metric.duplicates += int(j in candidates)
            metric.unsupported += int(not supported[j])
    by_class = {label: row.finish() for label, row in sorted(rows.items())}
    # A transition is between consecutive segments, not a jump over another action.
    ref_pairs = {(i, i+1) for i in range(len(r)-1)
                 if r[i+1].span.start_ns-r[i].span.end_ns <= max_transition_gap_ns
                 and reviewed.contains(r[i].span.start_ns, r[i+1].span.end_ns)}
    found = set()
    tfp = tunknown = 0
    for j in range(len(p)-1):
        a, b = p[j], p[j+1]
        if (b.span.start_ns-a.span.end_ns > max_transition_gap_ns
                or not observed.contains(a.span.start_ns, b.span.end_ns, b.confirmation_ns)):
            continue  # no transition claim through an observation gap
        if not reviewed.contains(a.span.start_ns, b.span.end_ns, b.confirmation_ns):
            tunknown += 1
        elif (pair := (matches.get(j), matches.get(j+1))) in ref_pairs:
            found.add(pair)
        else:
            tfp += 1
    transitions = Counts(tp=len(found), fp=tfp, fn=len(ref_pairs)-len(found), unknown=tunknown)
    return ActionReport(_sum_counts(by_class.values()), by_class, transitions, trial.duration_ns,
                        reviewed.total, observed.total, _intersection(reviewed, observed))


@dataclass(slots=True)
class _ReportAccumulator:
    """Keep exact group/class totals, not one report per input session."""

    counts: _CountAccumulator = field(default_factory=_CountAccumulator)
    by_class: defaultdict[int, _CountAccumulator] = field(
        default_factory=lambda: defaultdict(_CountAccumulator))
    transitions: _CountAccumulator = field(default_factory=_CountAccumulator)
    scheduled_ns: int = 0
    reviewed_ns: int = 0
    observed_ns: int = 0
    reviewed_observed_ns: int = 0

    def add(self, report: ActionReport) -> None:
        # Global delays retain session order, not a regrouping by class.
        self.counts.add(report.counts)
        for label, count in report.by_class.items():
            self.by_class[label].add(count)
        self.transitions.add(report.transitions)
        self.scheduled_ns += report.scheduled_ns
        self.reviewed_ns += report.reviewed_ns
        self.observed_ns += report.observed_ns
        self.reviewed_observed_ns += report.reviewed_observed_ns

    def finish(self) -> ActionReport:
        return ActionReport(self.counts.finish(),
                            {label: row.finish() for label, row in sorted(self.by_class.items())},
                            self.transitions.finish(), self.scheduled_ns,
                            self.reviewed_ns, self.observed_ns, self.reviewed_observed_ns)


def _combine(reports: Iterable[ActionReport]) -> ActionReport:
    accumulator = _ReportAccumulator()
    for report in reports:
        accumulator.add(report)
    return accumulator.finish()

def evaluate_action_trials(trials: Iterable[ActionTrial], *, iou_numerator: int = 1,
                           iou_denominator: int = 2, max_transition_gap_ns: int = 0
                           ) -> tuple[ActionReport, dict[str, ActionReport]]:
    """One whole trial per unique session; group reports are not independent CIs."""
    _threshold(iou_numerator, iou_denominator, max_transition_gap_ns)
    sessions: set[str] = set()
    groups: defaultdict[str, _ReportAccumulator] = defaultdict(_ReportAccumulator)
    total = _ReportAccumulator()
    for trial in trials:
        if type(trial) is not ActionTrial or trial.session in sessions:
            raise ValueError('Invalid or repeated session')
        sessions.add(trial.session)
        report = evaluate_action_trial(trial, iou_numerator=iou_numerator,
                                       iou_denominator=iou_denominator,
                                       max_transition_gap_ns=max_transition_gap_ns)
        total.add(report)
        groups[trial.group].add(report)
    return total.finish(), {group: row.finish() for group, row in sorted(groups.items())}


def evaluate_aligned_actions(
    methods: Mapping[str, Iterable[ActionTrial]], *, iou_numerator: int = 1,
    iou_denominator: int = 2, max_transition_gap_ns: int = 0,
) -> dict[str, tuple[ActionReport, dict[str, ActionReport]]]:
    """Evaluate the same reviewed sessions in first-method order, one method at a time.

    Adjacent reviewed intervals are equivalent. Observations and predictions
    may differ. Callers must still establish source identity, authorization,
    group independence and a common time basis outside this comparison.
    """
    if len(methods) < 2 or any(type(name) is not str or not name for name in methods):
        raise ValueError('Expected at least two named methods')
    expected: dict[str, tuple[str, int, tuple[Interval, ...], tuple[ReferenceAction, ...]]] = {}
    reports = {}
    for name, trials in methods.items():
        indexed: dict[str, ActionTrial] = {}
        for trial in trials:
            if type(trial) is not ActionTrial or trial.session in indexed:
                raise ValueError('Invalid or repeated session')
            scope = (trial.group, trial.duration_ns,
                     tuple(_Coverage(trial.reviewed, trial.duration_ns).spans), trial.reference)
            if not reports:
                expected[trial.session] = scope
            elif expected.get(trial.session) != scope:
                raise ValueError('Unmatched session, group, duration, review or reference')
            indexed[trial.session] = trial
        if not indexed or len(indexed) != len(expected):
            raise ValueError('Missing sessions')
        reports[name] = evaluate_action_trials(
            (indexed[key] for key in expected), iou_numerator=iou_numerator,
            iou_denominator=iou_denominator, max_transition_gap_ns=max_transition_gap_ns,
        )
    return reports


@dataclass(frozen=True, slots=True)
class ActionBlock:
    """Local evaluation trial with its exact span in the original clip."""

    clip_span: Interval
    trial: ActionTrial


def _partition_coverage(spans: tuple[Interval, ...], edges: tuple[int, ...]) -> list[list[Interval]]:
    rows: list[list[Interval]] = [[] for _ in edges[1:]]
    i = 0
    for span in spans:
        while edges[i + 1] <= span.start_ns:
            i += 1
        while True:
            origin, end = edges[i], edges[i + 1]
            rows[i].append(Interval(max(span.start_ns, origin) - origin, min(span.end_ns, end) - origin))
            if span.end_ns <= end:
                break
            i += 1
    return rows


def partition_action_trial(trial: ActionTrial, cuts_ns: tuple[int, ...]) -> tuple[ActionBlock, ...]:
    """Split an r1 evaluation clip at explicit cuts, never inferred from scores.

    Preserve every reference, prediction and nanosecond of exposure. A reference
    or prediction straddling a cut requires adjudication before any partitioned
    metrics can be published. Never split the action into artificial positives.
    """
    if type(trial) is not ActionTrial or type(cuts_ns) is not tuple:
        raise ValueError('Expected an action trial and explicit cuts tuple')
    if not cuts_ns:
        # A zero-origin block needs no coordinate conversion. Keep the r1
        # exclusive-end guard and the same validated, block-local identity.
        for index, item in enumerate(trial.predicted):
            if item.confirmation_ns >= item.span.end_ns:
                raise ValueError(f'Prediction index {index} lacks a strict exclusive end')
        local = ActionTrial(f'{trial.session}:block:0', trial.group, trial.duration_ns,
                            trial.reviewed, trial.observed, trial.reference, trial.predicted)
        return (ActionBlock(Interval(0, trial.duration_ns), local),)
    previous = 0
    for cut in cuts_ns:
        if not _ns(cut) or not previous < cut < trial.duration_ns:
            raise ValueError('Cuts must be strictly ordered inside the clip')
        previous = cut
    edges = (0, *cuts_ns, trial.duration_ns)
    refs: list[list[ReferenceAction]] = [[] for _ in edges[1:]]
    preds: list[list[PredictedAction]] = [[] for _ in edges[1:]]
    for index, item in enumerate(trial.reference):
        i = bisect_right(cuts_ns, item.span.start_ns)
        origin, end = edges[i], edges[i + 1]
        if item.span.end_ns > end:
            raise ValueError(f'Reference index {index} crosses cut; adjudication required')
        refs[i].append(ReferenceAction(item.label, Interval(item.span.start_ns - origin, item.span.end_ns - origin)))
    for index, item in enumerate(trial.predicted):
        i = bisect_right(cuts_ns, item.span.start_ns)
        origin, end = edges[i], edges[i + 1]
        if item.span.end_ns > end:
            raise ValueError(f'Prediction index {index} crosses cut; adjudication required')
        if item.confirmation_ns >= item.span.end_ns:
            raise ValueError(f'Prediction index {index} lacks a strict exclusive end')
        preds[i].append(PredictedAction(item.label, Interval(item.span.start_ns - origin, item.span.end_ns - origin),
                                        item.confirmation_ns - origin))
    reviewed = _partition_coverage(trial.reviewed, edges)
    observed = _partition_coverage(trial.observed, edges)
    return tuple(ActionBlock(Interval(origin, end),
                             ActionTrial(f'{trial.session}:block:{i}', trial.group, end - origin,
                                         tuple(reviewed[i]), tuple(observed[i]), tuple(refs[i]), tuple(preds[i])))
                 for i, (origin, end) in enumerate(zip(edges, edges[1:])))
