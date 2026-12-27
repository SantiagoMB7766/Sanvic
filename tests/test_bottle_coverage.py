"""Generated native schedules, independently counted by assigning quota slots."""

from dataclasses import asdict, replace
from itertools import combinations, product
import json

import pytest

from tools.bottle_coverage import CoveragePlan, Need, Support, audit_coverage
from test_bottle_reference import _build, _example, _lines, _pin, _sha


P, N, G = "positive", "negative", "gap"


def _labeled(states, labels):
    scope, data = _example(states)
    rows = list(map(json.loads, data[3].splitlines()))
    for row, names in zip(rows, labels, strict=True):
        row["conditions"] = names
    buf = _lines(rows)
    return replace(scope, schedule_sha256=_sha(buf)), (*data[:3], buf)


def _audit(scope, data, plan, **overrides):
    allowed = {scope.commitment(), plan.commitment()}
    kw = dict(resolve=lambda: scope, current=lambda k: k in allowed,
              clock=lambda: 10, recipient="operator")
    kw.update(overrides)
    return audit_coverage(*data, plan=plan, **kw)


def test_different_photos_never_supply_different_parts_of_one_requirement():
    scope, data = _labeled((P, N, P, P, N, N, G, P),
                           [("dim",), ("edge",), ("dim",), ("edge",), ("dim", "edge"),
                            ("edge",), ("dim", "edge"), ("dim", "edge")])
    needs = (Need(P, 1, ("dim", "edge")), Need(N, 1, ("dim", "edge")), Need(P, 2, ("dim",)),
             Need(N, 1, ("edge",)), Need("negative_only", 1, ("edge",)), Need(P, 1, ("new",)))
    plan = CoveragePlan(scope.commitment(), needs)
    out = _audit(scope, data, plan)
    assert out.plan_sha256 == _pin(["bottle-coverage-train-v1", asdict(plan)])
    assert out.reference_sha256 == _sha(_build(scope, data))
    assert (out.stills, out.gaps, out.groups) == (8, 1, 4)
    assert (out.incomplete_groups, out.mixed_groups, out.competing_groups) == (1, 1, 2)
    assert out.support == (
        Support(3, 1, 0, 0), Support(3, 1, 1, 1), Support(5, 1, 2, 2),
        Support(6, 1, 3, 2), Support(6, 1, 2, 1), Support(0, 0, 0, 0),
    )
    assert out.budget.required == 7 and out.budget.shortfall == 4
    assert _audit(scope, data, replace(plan, withdrawals=2)).budget.shortfall == 6
    assert _audit(scope, data, replace(plan, withdrawals=4)).budget.shortfall == 7
    with pytest.raises(ValueError):
        _audit(scope, data, replace(plan, withdrawals=5))


def test_incomplete_group_excluded_even_when_gap_is_outside_the_slice():
    scope, data = _labeled((P, G, N, G), [("near",), (), ("near",), ("far",)])
    plan = CoveragePlan(scope.commitment(), (Need(P, 1, ("near",)), Need(N, 1, ("near",))))
    out = _audit(scope, data, plan)
    assert out.gaps == out.incomplete_groups == 2
    assert out.support == (Support(2, 0, 0, 0),) * 2
    assert out.budget.shortfall == 2


def test_height_limit_is_inclusive_in_native_pixels_and_requires_one_actual_box():
    # Second rectangles have heights 8/13, 9/14, 10/15 and 11/16.
    scope, data = _example((P, P, P, P, N))
    needs = tuple(Need(P, 1, max_height=limit) for limit in ((8, 13), (2, 3), (3, 5), (1, 1)))
    out = _audit(scope, data, CoveragePlan(scope.commitment(), needs))
    assert out.support == (
        Support(5, 0, 1, 1), Support(5, 0, 3, 2), Support(5, 0, 0, 0), Support(5, 0, 4, 2),
    )
    assert out.budget.shortfall == 2


def test_sufficient_marginal_support_hides_a_one_group_shortfall():
    scope, data = _labeled((P, N, N, N, N, N), [("a", "b"), (), (), (), (), ()])
    needs = (Need(P, 1, ("a",)), Need(P, 1, ("b",)), Need("negative_only", 1))
    out = _audit(scope, data, CoveragePlan(scope.commitment(), needs))
    assert out.groups == out.budget.required == 3
    assert [s.usable_groups for s in out.support] == [1, 1, 2]
    assert out.budget.shortfall == 1
    assert out.budget.bottleneck.conditions == (0, 1)


def test_labels_match_exactly_and_only_on_its_own_still():
    scope, data = _labeled((P, N, P, P), [("luz:Baja",), ("borde:Sí",), ("luz:baja",), ()])
    needs = (Need(P, 1, ("luz:Baja",)), Need(P, 1, ("borde:Sí",)), Need(N, 1, ("borde:Sí",)))
    out = _audit(scope, data, CoveragePlan(scope.commitment(), needs))
    assert out.support == (Support(1, 0, 1, 1), Support(1, 0, 0, 0), Support(1, 0, 1, 1))
    assert out.budget.shortfall == 2


def _worst(offers, slots, withdrawn):
    """Direct assignment or skip, without masks or the subset formula."""
    def missing(left, available):
        if not left:
            return 0
        first, *rest = left
        result = 1 + missing(rest, available)
        for g in available:
            if first in offers[g]:
                result = min(result, missing(rest, available - {g}))
        return result

    groups = set(range(len(offers)))
    return max(missing(slots, groups - set(removed)) for removed in combinations(groups, withdrawn))


@pytest.mark.parametrize("states", list(product((P, N, G), repeat=4)))
def test_all_two_pair_patterns_and_loss_of_a_group(states):
    labels = [("a",), ("b",), ("b", "a"), ("a",)]
    needs = (Need(P, 1, ("a",)), Need(P, 1, ("b",)), Need(N, 1), Need("negative_only", 1))
    scope, data = _labeled(states, labels)
    options = []
    for i in (0, 2):
        choices = set()
        pair = states[i:i+2]
        if G not in pair:
            for j in (i, i+1):
                if states[j] == P:
                    choices.update(labels[j])
                else:
                    choices.add("absent")
            if pair == (N, N):
                choices.add("only")
        options.append(choices)
    slots = ("a", "b", "absent", "only")
    for loss in (0, 1):
        plan = CoveragePlan(scope.commitment(), needs, loss)
        result = _audit(scope, data, plan)
        assert result.budget.shortfall == _worst(options, slots, loss)
        assert result.competing_groups == sum(len(names) > 1 for names in options)
        assert [s.usable_groups for s in result.support] == [
            sum(label in names for names in options) for label in slots
        ]


def test_external_authority_checked_until_results_and_no_rollback():
    scope, data = _example()
    plan = CoveragePlan(scope.commitment(), (Need(P, 1),))
    log = []
    _audit(scope, data, plan, current=lambda k: log.append(k) is None)
    assert len(log) > 2 * len(scope.decisions)
    assert log == [scope.commitment(), plan.commitment()] * (len(log) // 2)
    for i in range(len(log)):
        ticks = iter([True] * i + [False])
        with pytest.raises(PermissionError):
            _audit(scope, data, plan, current=lambda key: next(ticks))
    for i in range(len(log) // 2):
        times = iter([14] * i + [13 if i else 9])
        with pytest.raises(PermissionError):
            _audit(scope, data, plan, clock=lambda: next(times))
    for opts in (dict(current=lambda key: 1), dict(clock=lambda: 20), dict(clock=lambda: 11.0),
                 dict(resolve=lambda: None), dict(recipient="unknown")):
        with pytest.raises(PermissionError):
            _audit(scope, data, plan, **opts)


def test_plan_bound_to_both_uses_content_and_order():
    scope, data = _example()
    plan = CoveragePlan(scope.commitment(), (Need(P, 1), Need(N, 1)))
    accepted = {scope.commitment(), plan.commitment()}
    for other in (replace(plan, withdrawals=1), replace(plan, needs=plan.needs[::-1]),
                  replace(plan, needs=(Need(P, 2), Need(N, 1))),
                  replace(plan, needs=(Need(P, 1, ("dim",)), Need(N, 1))),
                  replace(plan, needs=(Need(P, 1, max_height=(1, 2)), Need(N, 1)))):
        with pytest.raises(PermissionError):
            _audit(scope, data, other, current=lambda k: k in accepted)
    hold = replace(scope, withheld_keys=frozenset({"related"}))
    with pytest.raises(PermissionError):
        _audit(hold, data, plan)
    with pytest.raises(PermissionError, match="Withheld"):
        _audit(hold, data, replace(plan, reference_scope=hold.commitment()))
    with pytest.raises(ValueError):
        _audit(scope, (*data[:3], data[3].replace(b"generated", b"tested")), plan)


@pytest.mark.parametrize("part", ["validation", "test"])
def test_train_only(part):
    scope, data = _example(partition=part)
    with pytest.raises(ValueError):
        _audit(scope, data, CoveragePlan(scope.commitment(), (Need(N, 1),)))


@pytest.mark.parametrize("args", [
    ("unknown", 1), (N, False), (P, 0), (P, 10_001), (P, 1, ["a"]),
    (P, 1, ("a", "a")), (N, 1, ("b", "a")), (P, 1, ("missing ",)),
    (P, 1, ("",)), (P, 1, ("a\nb",)), (P, 1, ("a" * 65,)), (P, 1, (None,)),
    (P, 1, tuple(f"a{i:02d}" for i in range(33))), (P, 1, (), (0, 1)),
    (N, 1, (), (1, 2)), (P, 1, (), (True, 1)), (P, 1, (), [1, 2]),
    (P, 1, (), (1, 0)), (P, 1, (), (3, 2)), (P, 1, (), (2, 4)), (P, 1, (), (1, 1_000_001)),
])
def test_malformed_requirement(args):
    with pytest.raises(ValueError):
        Need(*args)


@pytest.mark.parametrize("changes", [
    dict(reference_scope="invalid"), dict(needs=()), dict(needs=[Need(N, 1)]),
    dict(needs=(None,)), dict(needs=(Need(N, 1), Need(N, 2))), dict(withdrawals=-1),
    dict(needs=tuple(Need(P, 1, (str(i),)) for i in range(17))), dict(withdrawals=True),
    dict(withdrawals=1001),
])
def test_malformed_plan(changes):
    plan = CoveragePlan(_pin("example"), (Need(P, 1),))
    with pytest.raises(ValueError):
        replace(plan, **changes)
