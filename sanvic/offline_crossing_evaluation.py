"""Diagnostic evaluation of preannotated, single-crossing offline windows.

All times are video-position nanoseconds, not wall-clock processing latency.
The inputs are explicit references, evaluable coverage and emitted candidates;
no detector output is promoted to ground truth and no runtime contract changes.
"""

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

_MAX_NS = 2**63 - 1
_HOUR_NS = 3_600_000_000_000


def _ns(value: int) -> None:
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        raise ValueError("Expected unsigned 63-bit nanoseconds")


def _direction(value: int) -> None:
    if type(value) is not int or value not in (-1, 1):
        raise ValueError("Expected direction -1 or +1")


@dataclass(frozen=True, slots=True)
class Span:
    """Half-open interval of scheduled or evaluable video time."""
    start_ns: int
    end_ns: int

    def __post_init__(self) -> None:
        _ns(self.start_ns)
        _ns(self.end_ns)
        if self.start_ns >= self.end_ns:
            raise ValueError("Empty or reversed span")

    @property
    def duration_ns(self) -> int:
        return self.end_ns - self.start_ns


@dataclass(frozen=True, slots=True)
class Emission:
    """Observed bracket endpoints, both included, emitted at its end."""
    start_ns: int
    end_ns: int
    direction: int

    def __post_init__(self) -> None:
        Span(self.start_ns, self.end_ns)
        _direction(self.direction)


@dataclass(frozen=True, slots=True)
class Reference:
    completion: Span
    direction: int

    def __post_init__(self) -> None:
        if type(self.completion) is not Span:
            raise ValueError("Expected explicit completion span")
        _direction(self.direction)


@dataclass(frozen=True, slots=True)
class Trial:
    session: str
    group: str
    window: Span
    label: Literal["positive", "negative", "ambiguous"]
    coverage: tuple[Span, ...]
    emissions: tuple[Emission, ...]
    reference: Reference | None = None

    def __post_init__(self) -> None:
        if any(type(s) is not str or not s for s in (self.session, self.group)):
            raise ValueError("Expected session and group")
        if type(self.window) is not Span or self.label not in ("positive", "negative", "ambiguous"):
            raise ValueError("Invalid window or label")
        if (self.label == "positive") != (type(self.reference) is Reference):
            raise ValueError("Only positive windows require a reference")
        if self.label != "positive" and self.reference is not None:
            raise ValueError("Unexpected reference")
        if self.reference is not None:
            ref = self.reference.completion
            if not self.window.start_ns <= ref.start_ns < ref.end_ns <= self.window.end_ns:
                raise ValueError("Reference outside window")
        if type(self.coverage) is not tuple or type(self.emissions) is not tuple:
            raise ValueError("Expected explicit tuples")
        if self.label == "ambiguous" and self.coverage:
            raise ValueError("Mandatory-abstention window cannot be evaluable")
        previous = self.window.start_ns
        for span in self.coverage:
            if type(span) is not Span or not previous <= span.start_ns < span.end_ns <= self.window.end_ns:
                raise ValueError("Coverage outside window, overlapping or unordered")
            previous = span.end_ns
        previous = self.window.start_ns
        for event in self.emissions:
            if (type(event) is not Emission or not self.window.start_ns <= event.start_ns
                    or not previous <= event.end_ns < self.window.end_ns):
                raise ValueError("Emission outside window or unordered")
            previous = event.end_ns


@dataclass(frozen=True, slots=True)
class Metrics:
    windows: int = 0
    positive_windows: int = 0
    negative_windows: int = 0
    ambiguous_windows: int = 0
    tp: int = 0
    fp_known: int = 0
    fn: int = 0
    duplicates: int = 0
    mandatory_violations: int = 0
    ambiguous_emissions: int = 0
    negative_fp: int = 0
    scheduled_ns: int = 0
    evaluable_ns: int = 0
    negative_evaluable_ns: int = 0
    delay_upper_ns: tuple[int, ...] = ()

    @property
    def precision_known(self) -> float | None:
        n = self.tp + self.fp_known
        return self.tp / n if n else None

    @property
    def recall(self) -> float | None:
        return self.tp / self.positive_windows if self.positive_windows else None

    @property
    def coverage_fraction(self) -> float | None:
        return self.evaluable_ns / self.scheduled_ns if self.scheduled_ns else None

    @property
    def negative_fp_per_hour(self) -> float | None:
        return self.negative_fp * _HOUR_NS / self.negative_evaluable_ns if self.negative_evaluable_ns else None

    def delay_quantile_ns(self, percentile: int, *, include_missed: bool) -> int | None:
        """Nearest rank; None when undefined or rank reaches an omitted positive."""
        if type(percentile) is not int or not 1 <= percentile <= 100 or type(include_missed) is not bool:
            raise ValueError("Invalid quantile parameters")
        n = self.positive_windows if include_missed else self.tp
        rank = (percentile * n + 99) // 100
        if not rank or rank > len(self.delay_upper_ns):
            return None
        return sorted(self.delay_upper_ns)[rank - 1]


def evaluate_trial(trial: Trial, *, tolerance_ns: int) -> Metrics:
    """Match earliest eligible emission once; count all other known emissions FP.

    The matching rule is diagnostic, not a frozen acceptance protocol. Coverage
    is supplied independently; adjacent spans are joined, gaps are not bridged.
    """
    if type(trial) is not Trial:
        raise ValueError("Expected trial")
    _ns(tolerance_ns)
    merged: list[Span] = []
    for span in trial.coverage:
        if merged and merged[-1].end_ns == span.start_ns:
            merged[-1] = Span(merged[-1].start_ns, span.end_ns)
        else:
            merged.append(span)
    starts = [span.start_ns for span in merged]
    evaluable = sum(span.duration_ns for span in merged)
    tp = fp = duplicates = violations = ambiguous = 0
    delays: tuple[int, ...] = ()
    reference = trial.reference
    for event in trial.emissions:
        index = bisect_right(starts, event.start_ns) - 1
        covered = index >= 0 and event.end_ns < merged[index].end_ns
        if trial.label == "ambiguous":
            ambiguous += 1
            violations += 1
            continue
        eligible = (
            covered and reference is not None and event.direction == reference.direction
            and reference.completion.start_ns - tolerance_ns <= event.end_ns
            < reference.completion.end_ns + tolerance_ns
        )
        if not covered:
            violations += 1
        if eligible and not tp:
            tp = 1
            assert reference is not None
            delays = (event.end_ns - reference.completion.start_ns,)
        else:
            fp += 1
            duplicates += int(eligible)
    positive = int(trial.label == "positive")
    negative = int(trial.label == "negative")
    return Metrics(
        windows=1, positive_windows=positive, negative_windows=negative,
        ambiguous_windows=int(trial.label == "ambiguous"), tp=tp, fp_known=fp,
        fn=positive-tp, duplicates=duplicates, mandatory_violations=violations,
        ambiguous_emissions=ambiguous, negative_fp=fp if negative else 0,
        scheduled_ns=trial.window.duration_ns, evaluable_ns=evaluable,
        negative_evaluable_ns=evaluable if negative else 0, delay_upper_ns=delays,
    )


_COUNT_FIELDS = tuple(name for name in Metrics.__dataclass_fields__ if name != "delay_upper_ns")


class _Accumulator:
    def __init__(self) -> None:
        self.counts = dict.fromkeys(_COUNT_FIELDS, 0)
        self.delays: list[int] = []

    def add(self, metric: Metrics) -> None:
        for name in _COUNT_FIELDS:
            self.counts[name] += getattr(metric, name)
        self.delays.extend(metric.delay_upper_ns)

    def finish(self) -> Metrics:
        return Metrics(**self.counts, delay_upper_ns=tuple(self.delays))


def evaluate_windows(trials: Iterable[Trial], *, tolerance_ns: int) -> tuple[Metrics, dict[str, Metrics]]:
    """One pass over windows sorted by session and time, no double exposure.

    Memory depends on group count and matched delays, not frame count.
    Group results are supports, not independent confidence intervals.
    """
    _ns(tolerance_ns)
    total = _Accumulator()
    groups: dict[str, _Accumulator] = {}
    previous: Trial | None = None
    for trial in trials:
        if type(trial) is not Trial:
            raise ValueError("Expected trial")
        if previous is not None:
            if trial.session < previous.session or (trial.session == previous.session and (
                trial.window.start_ns < previous.window.end_ns or trial.group != previous.group
            )):
                raise ValueError("Unordered or overlapping session windows, or group changed")
        metric = evaluate_trial(trial, tolerance_ns=tolerance_ns)
        total.add(metric)
        if trial.group not in groups:
            groups[trial.group] = _Accumulator()
        groups[trial.group].add(metric)
        previous = trial
    return total.finish(), {group: accumulator.finish() for group, accumulator in groups.items()}
