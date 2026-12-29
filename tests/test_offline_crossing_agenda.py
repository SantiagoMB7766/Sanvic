from dataclasses import replace
from fractions import Fraction
from random import Random

import pytest

from sanvic.offline_crossing_agenda import ScheduledSession, crossing_agenda
from sanvic.offline_crossing_evaluation import Reference, Span, Trial


def plan(session, group, start, end, label, direction=1):
    reference = Reference(Span(start, end), direction) if label == "positive" else None
    return Trial(session, group, Span(start, end), label, (), (), reference)


def test_ambiguous_and_unassigned_are_not_negative():
    schedule = {"a": ScheduledSession("g", 100), "b": ScheduledSession("h", 100),
                "c": ScheduledSession("h", 100)}
    plans = (plan("a", "g", 0, 80, "negative"), plan("a", "g", 80, 90, "ambiguous"),
             plan("b", "h", 0, 100, "positive", -1))
    result = crossing_agenda(plans, scheduled=schedule)
    assert result.total.negative_ns == 80
    assert result.total.ambiguous_ns == 10
    assert result.total.unassigned_ns == 110
    assert result.total.coverage_ceiling == Fraction(3, 5)
    assert result.total.loss_budget_ns(Fraction(19, 20)) == -105
    assert result.total.positive_reverse == 1 and result.total.positive_forward == 0
    assert result.without_group["g"].coverage_ceiling == Fraction(1, 2)
    assert result.without_group["h"].coverage_ceiling == Fraction(4, 5)


def test_exact_ceiling_and_empty_remainder():
    schedule = {"a": ScheduledSession("g", 101)}
    plans = (plan("a", "g", 0, 96, "negative"),)
    result = crossing_agenda(plans, scheduled=schedule)
    assert result.total.loss_budget_ns(Fraction(19, 20)) == 0
    assert result.total.loss_budget_ns(Fraction(1)) == -5
    assert result.without_group["g"].coverage_ceiling is None
    assert result.without_group["g"].loss_budget_ns(Fraction(1)) is None
    assert crossing_agenda((), scheduled=schedule).total.unassigned_ns == 101


@pytest.mark.parametrize("duration", [True, 0, -1, 2**63, 1.0])
def test_bad_schedule_duration(duration):
    with pytest.raises(ValueError):
        ScheduledSession("g", duration)


def test_reject_changed_or_scored_plan():
    schedule = {"a": ScheduledSession("g", 100)}
    a = plan("a", "g", 0, 50, "negative")
    for invalid in (
        (replace(a, coverage=(Span(0, 10),)),),
        (replace(a, group="h"),),
        (replace(a, session="b"),),
        (replace(a, window=Span(0, 101)),),
        (a, a),
        (plan("a", "g", 60, 90, "negative"), a),
    ):
        with pytest.raises(ValueError):
            crossing_agenda(invalid, scheduled=schedule)
    with pytest.raises(ValueError):
        crossing_agenda((), scheduled={})
    with pytest.raises(ValueError):
        crossing_agenda((a,), scheduled=schedule).total.loss_budget_ns(.95)


def test_against_discrete_time_oracle_and_fresh_subsets():
    rng = Random(29)
    for _ in range(150):
        schedule = {}
        plans = []
        cells = {}
        for i in range(rng.randint(1, 10)):
            session = str(i)
            group = str(rng.randrange(4))
            duration = rng.randint(1, 50)
            schedule[session] = ScheduledSession(group, duration)
            cells[session] = ["unassigned"] * duration
            cursor = 0
            while cursor < duration:
                end = min(duration, cursor + rng.randint(1, 6))
                label = rng.choice(("positive", "negative", "ambiguous", "unassigned"))
                cells[session][cursor:end] = [label] * (end - cursor)
                if label != "unassigned":
                    plans.append(plan(session, group, cursor, end, label, rng.choice((-1, 1))))
                cursor = end
        result = crossing_agenda(tuple(plans), scheduled=schedule)
        all_cells = [cell for row in cells.values() for cell in row]
        assert result.total.scheduled_ns == len(all_cells)
        assert result.total.positive_ns == all_cells.count("positive")
        assert result.total.negative_ns == all_cells.count("negative")
        assert result.total.ambiguous_ns == all_cells.count("ambiguous")
        assert result.total.unassigned_ns == all_cells.count("unassigned")
        assert result.total.positive_forward + result.total.positive_reverse == sum(
            p.label == "positive" for p in plans)
        for group, row in result.without_group.items():
            kept = {s: item for s, item in schedule.items() if item.group != group}
            if kept:
                fresh = crossing_agenda(tuple(p for p in plans if p.session in kept), scheduled=kept)
                assert row == fresh.total
            else:
                assert row.scheduled_ns == 0 and row.sessions == 0
