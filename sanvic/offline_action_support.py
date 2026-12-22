"""Reference-level observational support; not explicit abstention or calibration."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from .offline_action_evaluation import ActionTrial, _Coverage, _match, _threshold, partition_action_trial


@dataclass(frozen=True, slots=True)
class SupportCounts:
    matched: int
    missed: int
    reference_ns: int
    observed_ns: int


@dataclass(frozen=True, slots=True)
class ReferenceSupport:
    unobserved: SupportCounts
    partial: SupportCounts
    complete: SupportCounts


@dataclass(frozen=True, slots=True)
class ActionSupportReport:
    total: ReferenceSupport
    by_group: dict[str, ReferenceSupport]
    by_class: dict[int, ReferenceSupport]
    session_count: int
    iou_numerator: int
    iou_denominator: int


def _reference_observed_ns(trial: ActionTrial, observed: _Coverage) -> Iterator[int]:
    """Linear intersection sweep; preserve gaps and half-open endpoints."""
    spans = observed.spans
    j = 0
    for reference in trial.reference:
        start, end = reference.span.start_ns, reference.span.end_ns
        while j < len(spans) and spans[j].end_ns <= start:
            j += 1
        covered = 0
        while j < len(spans) and spans[j].start_ns < end:
            span = spans[j]
            covered += min(end, span.end_ns) - max(start, span.start_ns)
            if span.end_ns > end:
                break
            j += 1
        yield covered


def _empty() -> list[list[int]]:
    return [[0, 0, 0, 0] for _ in range(3)]


def _add(counters: list[list[int]], bucket: int, hit: bool, duration: int, covered: int) -> None:
    row = counters[bucket]
    row[0 if hit else 1] += 1
    row[2] += duration
    row[3] += covered


def _finish(counters: list[list[int]]) -> ReferenceSupport:
    return ReferenceSupport(*(SupportCounts(*row) for row in counters))


def summarize_reference_support(
    trials: tuple[ActionTrial, ...], *, cuts_by_session: dict[str, tuple[int, ...]],
    iou_numerator: int, iou_denominator: int,
) -> ActionSupportReport:
    """Keep every reference, even if entirely omitted from observation.

    Support is a property of the supplied observed intervals, not a model's
    explicit abstention, probability, or the cause of an omission. A partial
    reference can still match under the existing rational IoU rule. The caller
    authenticates original sessions, frozen references, coverage and cuts.
    """
    _threshold(iou_numerator, iou_denominator, 0)
    if type(trials) is not tuple or not trials or type(cuts_by_session) is not dict:
        raise ValueError('Expected original trials and explicit cut map')
    sessions = set()
    for trial in trials:
        if type(trial) is not ActionTrial or trial.session in sessions:
            raise ValueError('Invalid or repeated original session')
        sessions.add(trial.session)
    if sessions != cuts_by_session.keys():
        raise ValueError('Require one explicit cut tuple per session')
    total = _empty()
    groups: defaultdict[str, list[list[int]]] = defaultdict(_empty)
    classes: defaultdict[int, list[list[int]]] = defaultdict(_empty)
    for original in trials:
        group = groups[original.group]
        for block in partition_action_trial(original, cuts_by_session[original.session]):
            trial = block.trial
            reviewed = _Coverage(trial.reviewed, trial.duration_ns)
            observed = _Coverage(trial.observed, trial.duration_ns)
            eligible = [reviewed.contains(p.span.start_ns, p.span.end_ns, p.confirmation_ns)
                        and observed.contains(p.span.start_ns, p.span.end_ns, p.confirmation_ns)
                        for p in trial.predicted]
            matches, _ = _match(trial.reference, trial.predicted, eligible, iou_numerator, iou_denominator)
            hits = set(matches.values())
            for i, (reference, covered) in enumerate(zip(trial.reference, _reference_observed_ns(trial, observed))):
                duration = reference.span.duration_ns
                bucket = 0 if covered == 0 else 2 if covered == duration else 1
                for rows in (total, group, classes[reference.label]):
                    _add(rows, bucket, i in hits, duration, covered)
    return ActionSupportReport(
        _finish(total), {k: _finish(v) for k, v in sorted(groups.items())},
        {k: _finish(v) for k, v in sorted(classes.items())}, len(sessions),
        iou_numerator, iou_denominator,
    )
