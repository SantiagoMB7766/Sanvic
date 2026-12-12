"""Offline localization of annotated objects under a fixed proposal budget."""

from dataclasses import dataclass

from .evaluation import _maximum_matching
from .object_evaluation import Box, _box_adjacency, _unit_number


@dataclass(frozen=True, slots=True)
class SpatialCount:
    budget: int
    offered: int
    matched: int
    missed: int
    false_positives: int | None
    unadjudicated: int
    omitted: bool


def spatial_curve(
    targets: tuple[Box, ...], ranked: tuple[Box, ...] | None, *,
    budgets: tuple[int, ...], min_iou: float, exhaustive: bool = False,
) -> tuple[SpatialCount, ...]:
    """Score one development image, independent of class, in frozen rank order.

    None means missing output, () an observed empty output. Both retain all
    annotated targets. Exhaustive requires external adjudication of the whole
    image under the same target definition, with no ignored regions.
    """
    if (type(budgets) is not tuple or not 1 <= len(budgets) <= 256
            or any(type(k) is not int or not 1 <= k <= 256 for k in budgets)
            or any(a >= b for a, b in zip(budgets, budgets[1:]))
            or not _unit_number(min_iou) or min_iou == 0 or type(exhaustive) is not bool):
        raise ValueError('Invalid spatial evaluation profile')
    proposals = () if ranked is None else ranked
    for boxes in (targets, proposals):
        if (type(boxes) is not tuple or len(boxes) > 256
                or any(type(box) is not Box for box in boxes)):
            raise ValueError('Expected at most 256 normalized boxes per side')

    # The existing matcher inserts left vertices in order. Each augmentation
    # preserves every already matched left vertex, though its partner can
    # change. Only counts, never pair identities, are valid for all prefixes.
    hits = _maximum_matching(_box_adjacency(proposals[:budgets[-1]], targets, min_iou))
    rows = []
    matched = previous = 0
    for budget in budgets:
        offered = min(budget, len(proposals))
        for index in range(previous, offered):
            matched += index in hits
        previous = offered
        remaining = offered - matched
        rows.append(SpatialCount(budget, offered, matched, len(targets) - matched,
                                 remaining if exhaustive and ranked is not None else None,
                                 0 if exhaustive else remaining, ranked is None))
    return tuple(rows)
