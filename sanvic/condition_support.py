"""Descriptive paired quality for overlapping, predeclared still-image strata."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .object_evaluation import Counts


@dataclass(slots=True)
class _Totals:
    baseline: Counts = Counts()
    candidate: Counts = Counts()
    frames: int = 0
    negatives: Counter = field(default_factory=Counter)

    def add(self, left: Counts, right: Counts) -> None:
        self.baseline += left
        self.candidate += right
        self.frames += 1
        if not (left.true_positives or left.false_negatives):
            self.negatives[bool(left.false_positives), bool(right.false_positives)] += 1


def _metrics(counts: Counts, alarms: int, negatives: int) -> dict:
    return dict(precision=counts.precision, recall=counts.recall, f1=counts.f1,
                alarm_rate=alarms / negatives if negatives else None)


def _without(a: Counts, b: Counts) -> Counts:
    return Counts(a.true_positives - b.true_positives, a.false_positives - b.false_positives,
                  a.false_negatives - b.false_negatives)


def _delta(total: _Totals, removed: _Totals) -> dict:
    remaining = total.negatives - removed.negatives
    n = sum(remaining.values())
    left = _metrics(_without(total.baseline, removed.baseline),
                    remaining[True, False] + remaining[True, True], n)
    right = _metrics(_without(total.candidate, removed.candidate),
                     remaining[False, True] + remaining[True, True], n)
    return {key: right[key] - value if value is not None and right[key] is not None else None
            for key, value in left.items()}


def _summarize(groups: dict[str, _Totals]) -> dict:
    total = _Totals()
    for part in groups.values():
        total.frames += part.frames
        total.baseline += part.baseline
        total.candidate += part.candidate
        total.negatives.update(part.negatives)
    delta = _delta(total, _Totals())
    draws = [_delta(total, part) for part in groups.values()]
    sensitivity = {}
    for key in delta:
        values = [row[key] for row in draws if row[key] is not None]
        sensitivity[key] = dict(min=min(values, default=None), max=max(values, default=None),
                                undefined=len(draws) - len(values))
    neg = total.negatives
    return dict(
        frames=total.frames, groups=len(groups),
        positive_groups=sum(g.frames > sum(g.negatives.values()) for g in groups.values()),
        negative_groups=sum(bool(g.negatives) for g in groups.values()),
        baseline=total.baseline.as_dict(), candidate=total.candidate.as_dict(),
        negative_frames=dict(total=sum(neg.values()), both_clear=neg[False, False],
                             baseline_only_alarm=neg[True, False],
                             candidate_only_alarm=neg[False, True], both_alarm=neg[True, True]),
        candidate_minus_baseline=delta, leave_one_group_out=sensitivity,
    )


class ConditionSupport:
    """Ordinal zero is reserved for stills without conditions."""

    def __init__(self, rows: tuple[tuple[int, ...], ...]) -> None:
        self._rows = rows
        self._groups = defaultdict(lambda: defaultdict(_Totals))

    def add(self, index: int, group: str, left: Counts, right: Counts) -> None:
        for ordinal in self._rows[index] or (0,):
            self._groups[ordinal][group].add(left, right)

    def report(self) -> dict:
        return dict(scope="overlapping_whole_stills", overall_additive=False,
                    strata=[dict(ordinal=k, **_summarize(v))
                            for k, v in sorted(self._groups.items())])
