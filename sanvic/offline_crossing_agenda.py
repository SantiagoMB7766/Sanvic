"""Prospective coverage accounting for an unscored single-crossing agenda."""

from collections import defaultdict
from dataclasses import dataclass, fields
from fractions import Fraction

from .offline_crossing_evaluation import Span, Trial


@dataclass(frozen=True, slots=True)
class ScheduledSession:
    group: str
    duration_ns: int

    def __post_init__(self) -> None:
        if type(self.group) is not str or not self.group:
            raise ValueError("Invalid group")
        Span(0, self.duration_ns)


@dataclass(frozen=True, slots=True)
class AgendaSupport:
    sessions: int = 0
    positive_windows: int = 0
    negative_windows: int = 0
    ambiguous_windows: int = 0
    positive_forward: int = 0
    positive_reverse: int = 0
    scheduled_ns: int = 0
    positive_ns: int = 0
    negative_ns: int = 0
    ambiguous_ns: int = 0

    @property
    def unassigned_ns(self) -> int:
        return self.scheduled_ns - self.positive_ns - self.negative_ns - self.ambiguous_ns

    @property
    def coverage_ceiling(self) -> Fraction | None:
        """Best possible whole-schedule coverage, not observed coverage."""
        if not self.scheduled_ns:
            return None
        return Fraction(self.positive_ns + self.negative_ns, self.scheduled_ns)

    def loss_budget_ns(self, target: Fraction) -> int | None:
        """Further loss permitted at target; negative means already infeasible."""
        if type(target) is not Fraction or not 0 <= target <= 1:
            raise ValueError("Expected an exact coverage target in [0, 1]")
        if not self.scheduled_ns:
            return None
        required = -(-self.scheduled_ns * target.numerator // target.denominator)
        return self.positive_ns + self.negative_ns - required


@dataclass(frozen=True, slots=True)
class CrossingAgenda:
    total: AgendaSupport
    by_group: dict[str, AgendaSupport]
    without_group: dict[str, AgendaSupport]


def crossing_agenda(
    plans: tuple[Trial, ...], *, scheduled: dict[str, ScheduledSession],
) -> CrossingAgenda:
    """Count all planned exposure, including sessions with no assigned windows.

    Plans have no coverage or emissions. Ordered half-open windows cannot
    overlap. Group identity and labels are external claims, not verified here.
    Never use a candidate's coverage to construct this agenda.
    """
    if type(plans) is not tuple or type(scheduled) is not dict or not scheduled:
        raise ValueError("Expected explicit plans and nonempty schedule")
    rows: defaultdict[str, dict[str, int]] = defaultdict(
        lambda: dict.fromkeys((f.name for f in fields(AgendaSupport)), 0)
    )
    for session, item in scheduled.items():
        if type(session) is not str or not session or type(item) is not ScheduledSession:
            raise ValueError("Invalid scheduled session")
        row = rows[item.group]
        row["sessions"] += 1
        row["scheduled_ns"] += item.duration_ns
    previous: Trial | None = None
    for plan in plans:
        if type(plan) is not Trial or plan.coverage or plan.emissions:
            raise ValueError("Expected unscored trial")
        item = scheduled.get(plan.session)
        if (item is None or item.group != plan.group or plan.window.end_ns > item.duration_ns
                or (previous is not None and (
                    plan.session < previous.session or (
                        plan.session == previous.session
                        and plan.window.start_ns < previous.window.end_ns
                    )
                ))):
            raise ValueError("Window outside schedule, wrong group, overlap or order")
        row = rows[item.group]
        row[plan.label + "_windows"] += 1
        row[plan.label + "_ns"] += plan.window.duration_ns
        if plan.reference is not None:
            row["positive_forward" if plan.reference.direction == 1 else "positive_reverse"] += 1
        previous = plan
    groups = {name: AgendaSupport(**row) for name, row in sorted(rows.items())}
    names = tuple(f.name for f in fields(AgendaSupport))
    total = AgendaSupport(**{n: sum(getattr(g, n) for g in groups.values()) for n in names})
    remaining = {
        name: AgendaSupport(**{n: getattr(total, n) - getattr(row, n) for n in names})
        for name, row in groups.items()
    }
    return CrossingAgenda(total, groups, remaining)
