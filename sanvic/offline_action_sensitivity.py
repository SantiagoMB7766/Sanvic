"""Leave one original group out of an already matched action comparison."""
from dataclasses import dataclass
from fractions import Fraction

from .offline_action_comparison import ActionComparison, ActionPairReport


@dataclass(frozen=True, slots=True)
class PairedSupport:
    references: int
    baseline_hits: int
    candidate_hits: int
    reviewed_negative_ns: int
    baseline_alerts: int
    candidate_alerts: int

    @property
    def recall_delta(self) -> Fraction | None:
        if not self.references:
            return None
        return Fraction(self.candidate_hits - self.baseline_hits, self.references)

    @property
    def alerts_per_negative_hour_delta(self) -> Fraction | None:
        if not self.reviewed_negative_ns:
            return None
        return Fraction((self.candidate_alerts - self.baseline_alerts) * 3_600_000_000_000,
                        self.reviewed_negative_ns)


@dataclass(frozen=True, slots=True)
class GroupSensitivity:
    overall: PairedSupport
    without_group: dict[str, PairedSupport]


def _support(pair: ActionPairReport) -> PairedSupport:
    a, b = pair.baseline.counts, pair.candidate.counts
    x, y = pair.baseline_negative, pair.candidate_negative
    values = (a.tp, a.fn, b.tp, b.fn, x.reviewed_negative_ns, y.reviewed_negative_ns,
              x.false_alerts, y.false_alerts)
    if (any(type(n) is not int or n < 0 for n in values)
            or a.tp + a.fn != b.tp + b.fn
            or x.reviewed_negative_ns != y.reviewed_negative_ns
            or (not x.reviewed_negative_ns and (x.false_alerts or y.false_alerts))):
        raise ValueError("Inconsistent paired support")
    return PairedSupport(a.tp + a.fn, a.tp, b.tp, x.reviewed_negative_ns,
                         x.false_alerts, y.false_alerts)


def _subtract(total: PairedSupport, part: PairedSupport) -> PairedSupport:
    return PairedSupport(
        total.references - part.references,
        total.baseline_hits - part.baseline_hits,
        total.candidate_hits - part.candidate_hits,
        total.reviewed_negative_ns - part.reviewed_negative_ns,
        total.baseline_alerts - part.baseline_alerts,
        total.candidate_alerts - part.candidate_alerts,
    )


def action_group_sensitivity(comparison: ActionComparison) -> GroupSensitivity:
    """Return candidate minus baseline, pooling remaining counts before division.

    Use the original compare_action_trials output. Groups need independent
    provenance outside this diagnostic. The omissions are not confidence bounds.
    """
    if (type(comparison) is not ActionComparison or not comparison.by_group
            or len(comparison.by_group) > comparison.session_count):
        raise ValueError("Expected grouped action comparison")
    total = _support(comparison.total)
    residual = total
    rows = {}
    for group, pair in comparison.by_group.items():
        part = _support(pair)
        residual = _subtract(residual, part)
        rows[group] = _subtract(total, part)
    if residual != PairedSupport(0, 0, 0, 0, 0, 0):
        raise ValueError("Group counts do not reconcile with total")
    return GroupSensitivity(total, rows)
