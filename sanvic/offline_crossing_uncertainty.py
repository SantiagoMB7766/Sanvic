"""Bounded diagnostic sensitivity of crossing metrics to whole-group resampling."""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass
from random import Random

from .offline_crossing_evaluation import Metrics

_MAX = 2**63 - 1
_HOUR_NS = 3_600_000_000_000
_NAMES = ('precision_known', 'recall', 'coverage_fraction', 'negative_fp_per_hour')


@dataclass(frozen=True, slots=True)
class Sensitivity:
    point: float | None
    leave_one_out: tuple[tuple[str, float | None], ...]
    bootstrap_defined: int
    bootstrap_undefined: int
    percentile_95: tuple[float, float] | None


@dataclass(frozen=True, slots=True)
class GroupSensitivity:
    group_count: int
    requested_replicates: int
    executed_replicates: int
    seed: int
    metrics: dict[str, Sensitivity]


def _pairs(m: Metrics) -> tuple[tuple[int, int], ...]:
    if type(m) is not Metrics:
        raise ValueError('Expected evaluator Metrics')
    counts = (m.tp, m.fp_known, m.fn, m.positive_windows, m.scheduled_ns,
              m.evaluable_ns, m.negative_fp, m.negative_evaluable_ns)
    if any(type(x) is not int or not 0 <= x <= _MAX for x in counts):
        raise ValueError('Expected bounded nonnegative integer supports')
    if (m.tp + m.fn != m.positive_windows or m.negative_fp > m.fp_known
            or not m.negative_evaluable_ns <= m.evaluable_ns <= m.scheduled_ns):
        raise ValueError('Inconsistent evaluator supports')
    return ((m.tp, m.tp + m.fp_known), (m.tp, m.positive_windows),
            (m.evaluable_ns, m.scheduled_ns), (m.negative_fp * _HOUR_NS, m.negative_evaluable_ns))


def _ratio(n: int, d: int) -> float | None:
    return n / d if d else None


def group_sensitivity(groups: Mapping[str, Metrics], *, replicates: int, seed: int) -> GroupSensitivity:
    """Pooled ratios, exact leave-one-group-out and whole-group bootstrap.

    Percentile range is diagnostic, not guaranteed 95% coverage. Suppress it
    if any draw is undefined or fewer than two groups exist. Groups must be
    predeclared independent units; the function cannot verify independence.
    """
    if not isinstance(groups, Mapping) or len(groups) > 128:
        raise ValueError('Expected at most 128 groups')
    if (type(replicates) is not int or not 1 <= replicates <= 10000
            or type(seed) is not int or not 0 <= seed <= _MAX
            or len(groups) * replicates > 1_000_000):
        raise ValueError('Invalid resampling budget or seed')
    if any(type(g) is not str or not g for g in groups):
        raise ValueError('Invalid group identifier')
    keys = sorted(groups)
    rows = [_pairs(groups[g]) for g in keys]
    totals = [(sum(row[j][0] for row in rows), sum(row[j][1] for row in rows))
              for j in range(len(_NAMES))]
    rng = Random(seed)
    samples: list[list[float]] = [[] for _ in _NAMES]
    executed = replicates if len(rows) >= 2 else 0
    for _ in range(executed):
        tp = predicted = positives = covered = scheduled = false_alerts = negative_ns = 0
        for _ in rows:
            row = rows[rng.randrange(len(rows))]
            # Precision and recall share the same TP numerator. Accumulate
            # integer supports directly, preserving every seeded group draw.
            tp += row[0][0]
            predicted += row[0][1]
            positives += row[1][1]
            covered += row[2][0]
            scheduled += row[2][1]
            false_alerts += row[3][0]
            negative_ns += row[3][1]
        for j, (n, d) in enumerate(((tp, predicted), (tp, positives),
                                    (covered, scheduled), (false_alerts, negative_ns))):
            if d:
                samples[j].append(n / d)
    result = {}
    for j, name in enumerate(_NAMES):
        n, d = totals[j]
        loo = tuple((key, _ratio(n-row[j][0], d-row[j][1]))
                    for key, row in zip(keys, rows, strict=True))
        values = samples[j]
        missing = executed - len(values)
        interval = None
        if executed and not missing:
            values.sort()
            # Nearest ranks ceil(.025*N) and ceil(.975*N), integer arithmetic.
            interval = (values[(executed + 39)//40 - 1],
                        values[(39*executed + 39)//40 - 1])
        result[name] = Sensitivity(_ratio(n, d), loo, len(values), missing, interval)
    return GroupSensitivity(len(rows), replicates, executed, seed, result)


@dataclass(frozen=True, slots=True)
class DelayQuantiles:
    """Signed video time. Missing positives rank after every matched delay."""

    matched: int
    missed: int
    conditional_ns: int | None
    including_missed_ns: int | None


@dataclass(frozen=True, slots=True)
class DelaySensitivity:
    percentile: int
    point: DelayQuantiles
    leave_one_out: dict[str, DelayQuantiles]


def delay_sensitivity(groups: Mapping[str, Metrics], *, percentile: int) -> DelaySensitivity:
    """Pool delays once, then remove each whole group without sorting again."""
    if type(percentile) is not int or not 1 <= percentile <= 100:
        raise ValueError('Invalid delay percentile')
    if not isinstance(groups, Mapping) or any(type(k) is not str or not k for k in groups):
        raise ValueError('Invalid delay groups')

    rows = sorted(groups.items())
    ordered: list[tuple[int, str]] = []
    missed = 0
    for key, metrics in rows:
        if (type(metrics) is not Metrics or type(metrics.delay_upper_ns) is not tuple
                or any(type(n) is not int or n < 0 for n in
                       (metrics.tp, metrics.fn, metrics.positive_windows))
                or metrics.tp + metrics.fn != metrics.positive_windows
                or len(metrics.delay_upper_ns) != metrics.tp
                or any(type(d) is not int or not -_MAX <= d <= _MAX
                       for d in metrics.delay_upper_ns)):
            raise ValueError('Inconsistent crossing delays')
        missed += metrics.fn
        ordered.extend((delay, key) for delay in metrics.delay_upper_ns)

    ordered.sort()
    # For each excluded hit store how many retained hits precede it.
    # This sequence stays sorted even for ties and consecutive exclusions.
    before: dict[str, list[int]] = {key: [] for key, _ in rows}
    for position, (_, key) in enumerate(ordered):
        offsets = before[key]
        offsets.append(position - len(offsets))

    def summarize(offsets: list[int], omissions: int) -> DelayQuantiles:
        hits = len(ordered) - len(offsets)

        def quantile(count: int) -> int | None:
            rank = (percentile * count + 99) // 100
            if not rank or rank > hits:
                return None
            skipped = bisect_left(offsets, rank)
            return ordered[rank - 1 + skipped][0]

        return DelayQuantiles(hits, omissions, quantile(hits), quantile(hits + omissions))

    return DelaySensitivity(percentile, summarize([], missed), {
        key: summarize(before[key], missed - m.fn) for key, m in rows
    })
