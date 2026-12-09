"""Paired group resampling of offline object counts, not a corpus validator."""

from collections.abc import Mapping, Sequence
import random

from .object_evaluation import Counts

_METRICS = ("precision", "recall", "f1")
_FIELDS = ("true_positives", "false_positives", "false_negatives")
_MAX_GROUPS = 10_000
_MAX_RESAMPLES = 10_000
_MAX_DRAWS = 1_000_000


def _validate_counts(counts: Counts) -> None:
    if type(counts) is not Counts or any(
        type(getattr(counts, field)) is not int or getattr(counts, field) < 0
        for field in _FIELDS
    ):
        raise ValueError("Expected nonnegative integer object counts")


def _subtract(total: Counts, part: Counts) -> Counts:
    return Counts(
        total.true_positives - part.true_positives,
        total.false_positives - part.false_positives,
        total.false_negatives - part.false_negatives,
    )


def _delta(left: Counts, right: Counts) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    for key in _METRICS:
        a, b = getattr(left, key), getattr(right, key)
        result[key] = None if a is None or b is None else b - a
    return result


def _quantile(sorted_values: Sequence[float], numerator: int) -> float:
    # Linear interpolation (type 7), with integer rank arithmetic for 2.5/97.5%.
    lo, rem = divmod((len(sorted_values) - 1) * numerator, 40)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * rem / 40


def compare_group_counts(
    groups: Mapping[str, tuple[Counts, Counts]], *, seed: int, resamples: int
) -> dict:
    """Compare baseline/candidate counts on already reconciled declared groups.

    The caller must establish group membership, support and annotation identity.
    Group IDs are sorted before sampling. The interval is descriptive only:
    this function cannot establish independence or population coverage.
    """
    n = len(groups)
    if not 1 <= n <= _MAX_GROUPS:
        raise ValueError("Group count outside budget")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("Invalid seed")
    if (
        type(resamples) is not int
        or not 1 <= resamples <= _MAX_RESAMPLES
        or n * resamples > _MAX_DRAWS
    ):
        raise ValueError("Bootstrap draw budget exceeded")
    if any(type(key) is not str or not key or len(key) > 256 for key in groups):
        raise ValueError("Invalid group identifier")
    ids = sorted(groups)
    pairs = [groups[key] for key in ids]
    total_a, total_b = Counts(), Counts()
    for pair in pairs:
        if type(pair) is not tuple or len(pair) != 2:
            raise ValueError("Expected paired counts")
        a, b = pair
        _validate_counts(a)
        _validate_counts(b)
        if a.true_positives + a.false_negatives != b.true_positives + b.false_negatives:
            raise ValueError("Paired reference support differs")
        total_a, total_b = total_a + a, total_b + b

    samples: dict[str, list[float]] = {key: [] for key in _METRICS}
    attempted = resamples if n >= 2 else 0
    rng = random.Random(seed)
    # Equal reference support was validated above. Accumulate exact integers
    # instead of allocating two Counts instances per draw; reconstruct FN from
    # support - TP only once per replicate. Preserve the RNG sequence.
    if attempted:
        draw_rows = [
            (a.true_positives + a.false_negatives, a.true_positives,
             a.false_positives, b.true_positives, b.false_positives)
            for a, b in pairs
        ]
    else:
        draw_rows = []
    for _ in range(attempted):
        support = atp = afp = btp = bfp = 0
        for _ in range(n):
            s, ap, af, bp, bf = draw_rows[rng.randrange(n)]
            support += s
            atp += ap
            afp += af
            btp += bp
            bfp += bf
        a = Counts(atp, afp, support - atp)
        b = Counts(btp, bfp, support - btp)
        for key, value in _delta(a, b).items():
            if value is not None:
                samples[key].append(value)
    intervals = {}
    for key, values in samples.items():
        values.sort()
        intervals[key] = {
            "defined": len(values),
            "undefined": attempted - len(values),
            "percentile_95": (
                [_quantile(values, 1), _quantile(values, 39)]
                if attempted and len(values) == attempted
                else None
            ),
        }
    return {
        "group_count": n,
        "baseline": total_a.as_dict(),
        "candidate": total_b.as_dict(),
        "delta": _delta(total_a, total_b),
        "leave_one_group_out": {
            key: _delta(_subtract(total_a, a), _subtract(total_b, b))
            for key, (a, b) in zip(ids, pairs)
        } if n >= 2 else {},
        "bootstrap": {
            "seed": seed,
            "requested": resamples,
            "attempted": attempted,
            "status": "descriptive" if attempted else "insufficient_groups",
            "metrics": intervals,
        },
        "group_independence_verified": False,
    }
