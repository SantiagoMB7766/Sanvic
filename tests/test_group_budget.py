from itertools import combinations, product

import pytest

from tools.group_budget import Bottleneck, GroupBudget, group_budget


def test_joint_shortage_despite_sufficient_marginal_counts_and_total():
    # Three declared families for three slots; only one serves the first two.
    assert group_budget((1, 1, 1), (3, 4, 4)) == GroupBudget(
        3, 1, Bottleneck((0, 1), 2, 1),
    )


def test_reallocation_after_withdrawal_and_tie_breaks():
    assert group_budget((1, 1), (1, 2, 3), withdrawals=1) == GroupBudget(
        2, 0, Bottleneck((0,), 1, 1),
    )
    assert group_budget((1, 1), (1, 2, 3), withdrawals=2) == GroupBudget(
        2, 1, Bottleneck((0,), 1, 0),
    )
    assert group_budget((1, 1), (3, 3, 3, 3)).bottleneck == Bottleneck((0, 1), 2, 4)


def _filled(quotas, masks):
    """Enumerate assignments directly, with an explicit option to skip."""
    if not masks:
        return 0
    head, *rest = masks
    best = _filled(quotas, rest)
    for i, count in enumerate(quotas):
        if count and head & (1 << i):
            remaining = list(quotas)
            remaining[i] -= 1
            best = max(best, 1 + _filled(remaining, rest))
    return best


@pytest.mark.parametrize("quotas", [(1, 1, 1), (1, 2, 1)])
def test_all_three_family_pools_and_all_withdrawal_counts(quotas):
    for families in product(range(8), repeat=3):
        for removed in range(4):
            actual = group_budget(quotas, families, withdrawals=removed)
            worst = min(_filled(quotas, remaining)
                        for remaining in combinations(families, 3 - removed))
            assert actual.required - actual.shortfall == worst
            witness = actual.bottleneck
            assert witness.required == sum(quotas[i] for i in witness.conditions)
            candidates = sum(any(mask & (1 << i) for i in witness.conditions)
                             for mask in families)
            assert witness.available == max(0, candidates - removed)
            assert actual.shortfall == max(0, witness.required - witness.available)


def test_empty_unused_repeated_and_largest_inputs():
    assert group_budget((2,), ()) == GroupBudget(2, 2, Bottleneck((0,), 2, 0))
    assert group_budget((1,), (0, 0, 1), withdrawals=2).shortfall == 1
    assert group_budget((1, 2), (3, 3, 3)).shortfall == 0
    report = group_budget((10_000,) * 16, (65535,) * 10_000, withdrawals=100)
    assert report == GroupBudget(160_000, 150_100, Bottleneck(tuple(range(16)), 160_000, 9900))


@pytest.mark.parametrize("quotas", [(), [1], (True,), (1.0,), (0,), (-1,), (10001,), (1,) * 17])
def test_invalid_quotas(quotas):
    with pytest.raises(ValueError, match="quotas"):
        group_budget(quotas, ())


@pytest.mark.parametrize("families", [[1], (True,), (-1,), (2,), (1.0,), (1,) * 10001])
def test_invalid_masks(families):
    with pytest.raises(ValueError, match="masks"):
        group_budget((1,), families)


@pytest.mark.parametrize("removed", [True, -1, 2, 1.0])
def test_invalid_withdrawals(removed):
    with pytest.raises(ValueError, match="withdrawals"):
        group_budget((1,), (0,), withdrawals=removed)
