"""Compare blinded anchor references without selecting or merging a reference."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import hypot, isfinite

from .offline_anchor_evaluation import AnchorReference
from .temporal import ObservationRef


@dataclass(frozen=True, slots=True)
class AnchorReviewComparison:
    ref: ObservationRef
    state_a: str | None
    state_b: str | None
    outcome: str
    lower_px: float | None = None
    upper_px: float | None = None


def compare_anchor_reviews(
    schedule: Iterable[ObservationRef], review_a: Iterable[AnchorReference],
    review_b: Iterable[AnchorReference], *, tolerance_px: float,
) -> Iterator[AnchorReviewComparison]:
    """One ordered session; every scheduled reference yields a comparison.

    Reviews may omit rows, but may not contain extra or reordered rows.
    Consume to exhaustion before trusting a report. Agreement does not
    establish independence, correctness or physical continuity.
    """
    if (type(tolerance_px) not in (int, float) or not isfinite(tolerance_px)
            or not 0 <= tolerance_px <= 1e6):
        raise ValueError("Invalid review tolerance")
    a, b = iter(review_a), iter(review_b)
    end = object()
    left, right = next(a, end), next(b, end)
    previous = None
    for ref in schedule:
        if (type(ref) is not ObservationRef or (previous is not None and (
            ref.session_id != previous.session_id or ref.frame_index <= previous.frame_index
            or ref.timestamp_ns < previous.timestamp_ns
        ))):
            raise ValueError("Invalid review schedule")
        previous = ref
        for row in (left, right):
            if row is not end and (type(row) is not AnchorReference
                    or row.ref.session_id != ref.session_id
                    or row.ref.frame_index < ref.frame_index
                    or (row.ref.frame_index == ref.frame_index and row.ref != ref)):
                raise ValueError("Review reference not in schedule")
        l = left if left is not end and left.ref == ref else None
        r = right if right is not end and right.ref == ref else None
        sa = l.state if l is not None else None
        sb = r.state if r is not None else None
        lower = upper = None
        if l is None or r is None:
            outcome = "missing_both" if l is None and r is None else (
                "missing_a" if l is None else "missing_b")
        elif "unknown" in (sa, sb):
            outcome = "unknown"
        elif sa != sb:
            outcome = "state_disagreement"
        elif sa != "visible":
            outcome = "same_nonvisible"
        else:
            assert l.rectangle is not None and r.rectangle is not None
            ax0, ay0, ax1, ay1 = l.rectangle
            bx0, by0, bx1, by1 = r.rectangle
            lower = hypot(max(ax0-bx1, bx0-ax1, 0), max(ay0-by1, by0-ay1, 0))
            upper = hypot(max(abs(ax0-bx1), abs(ax1-bx0)), max(abs(ay0-by1), abs(ay1-by0)))
            outcome = "within" if upper <= tolerance_px else (
                "outside" if lower > tolerance_px else "indeterminate")
        yield AnchorReviewComparison(ref, sa, sb, outcome, lower, upper)
        if l is not None:
            left = next(a, end)
        if r is not None:
            right = next(b, end)
    if left is not end or right is not end:
        raise ValueError("Review reference not in schedule")
