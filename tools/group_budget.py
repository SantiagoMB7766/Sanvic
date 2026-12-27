"""Offline collection planning with at most one example per declared family."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Bottleneck:
    """Zero-based conditions and the size of their joint pool after removals."""

    conditions: tuple[int, ...]
    required: int
    available: int


@dataclass(frozen=True)
class GroupBudget:
    """Best attainable coverage in the worst allowed withdrawal scenario."""

    required: int
    shortfall: int
    bottleneck: Bottleneck


def group_budget(
    quotas: tuple[int, ...], families: tuple[int, ...], *, withdrawals: int = 0,
) -> GroupBudget:
    """Count unfillable slots, with reassignment allowed after withdrawals.

    Each family occurs once. Bit i means it could supply one example for
    condition i; a zero mask offers none. The caller must establish eligibility
    and resolve shared origins before aggregating. No assignments are returned.
    """
    if (type(quotas) is not tuple or not 1 <= len(quotas) <= 16
            or any(type(q) is not int or not 1 <= q <= 10_000 for q in quotas)):
        raise ValueError("Expected 1..16 positive quotas, each at most 10000")
    size = 1 << len(quotas)
    if (type(families) is not tuple or len(families) > 10_000
            or any(type(m) is not int or not 0 <= m < size for m in families)):
        raise ValueError("Expected at most 10000 family masks over the given conditions")
    if type(withdrawals) is not int or not 0 <= withdrawals <= len(families):
        raise ValueError("Invalid number of family withdrawals")

    # Subset sums: counts[m] will include every family whose options lie
    # entirely within m. The complement query then counts each neighbor once.
    counts = [0] * size
    for mask in families:
        counts[mask] += 1
    demand = [0] * size
    for i, quota in enumerate(quotas):
        bit = 1 << i
        for mask in range(bit):
            demand[bit + mask] = quota + demand[mask]
        for start in range(bit, size, bit * 2):
            for mask in range(start, start + bit):
                counts[mask] += counts[mask - bit]

    # By Hall's theorem the largest deficit is the number of unfilled
    # slots. For each subset the worst withdrawal hits its own pool first.
    # Maxima over subsets and allowed withdrawals commute.
    def available(mask: int) -> int:
        neighbors = len(families) - counts[(size - 1) ^ mask]
        return max(0, neighbors - withdrawals)

    def priority(mask: int) -> tuple[int, int, int]:
        return demand[mask] - available(mask), -mask.bit_count(), -mask

    tightest = max(range(1, size), key=priority)
    pool = Bottleneck(
        tuple(i for i in range(len(quotas)) if tightest & (1 << i)),
        demand[tightest],
        available(tightest),
    )
    return GroupBudget(sum(quotas), max(0, pool.required - pool.available), pool)
