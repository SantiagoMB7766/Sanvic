"""Deadline recall for frozen offline action matches, without rematching."""
from bisect import bisect_left
from dataclasses import dataclass

from .offline_action_evaluation import Counts
from .temporal import MAX_NS


@dataclass(frozen=True, slots=True)
class DeadlineCounts:
    deadline_ns: int
    on_time: int
    late: int
    missed: int
    fp: int
    unknown: int

    @property
    def recall(self) -> float | None:
        total = self.on_time + self.late + self.missed
        return self.on_time / total if total else None


def action_deadlines(counts: Counts, deadlines_ns: tuple[int, ...]) -> tuple[DeadlineCounts, ...]:
    """Count confirmations by inclusive delay from reference onset.

    Pass action counts (global or per class), not transition counts.
    Early matches qualify even at zero. Late matches stay distinct from FP.
    """
    if (type(deadlines_ns) is not tuple or not deadlines_ns
            or any(type(d) is not int or not 0 <= d <= MAX_NS for d in deadlines_ns)
            or any(a >= b for a, b in zip(deadlines_ns, deadlines_ns[1:]))):
        raise ValueError("Expected strictly increasing nonnegative deadlines in ns")
    if (type(counts) is not Counts or type(counts.delays_ns) is not tuple
            or any(type(n) is not int or n < 0 for n in
                   (counts.tp, counts.fn, counts.fp, counts.unknown))
            or len(counts.delays_ns) != counts.tp):
        raise ValueError("Expected action counts with one delay per match")

    # Bin each match at its first eligible deadline, then accumulate across bins.
    bins = [0] * (len(deadlines_ns) + 1)
    for delay in counts.delays_ns:
        if type(delay) is not int or not -MAX_NS <= delay <= MAX_NS:
            raise ValueError("Invalid signed action delay")
        bins[bisect_left(deadlines_ns, delay)] += 1
    result = []
    on_time = 0
    for deadline, added in zip(deadlines_ns, bins):
        on_time += added
        result.append(DeadlineCounts(deadline, on_time, counts.tp - on_time,
                                     counts.fn, counts.fp, counts.unknown))
    return tuple(result)
