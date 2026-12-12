"""Independent, class-free localization contrast on adjudicated development rows."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .evaluation import _maximum_matching
from .object_evaluation import Box, _box_adjacency, _unit_number
from .offline_spatial_budget import SpatialCount, spatial_curve


@dataclass(frozen=True, slots=True)
class DevelopmentImage:
    """One image, all reviewed targets together, never one row per target."""

    key: str
    group: str
    status: Literal['reviewed', 'provisional', 'rejected']
    targets: tuple[Box, ...]
    exhaustive: bool = False


@dataclass(frozen=True, slots=True)
class RankedImage:
    """Frozen profile order. None is omitted, () is observed empty."""

    key: str
    ranked: tuple[tuple[Box, ...] | None, ...]


@dataclass(slots=True)
class PairedCounts:
    images: int = 0
    targets: int = 0
    baseline_hits: int = 0
    candidate_hits: int = 0
    baseline_offered: int = 0
    candidate_offered: int = 0
    baseline_omitted: int = 0
    candidate_omitted: int = 0
    common_min: int = 0
    common_max: int = 0
    paired_exhaustive_images: int = 0
    baseline_fp_paired: int = 0
    candidate_fp_paired: int = 0
    baseline_unadjudicated: int = 0
    candidate_unadjudicated: int = 0

    @property
    def gains(self) -> tuple[int, int]:
        return self.candidate_hits-self.common_max, self.candidate_hits-self.common_min

    @property
    def losses(self) -> tuple[int, int]:
        return self.baseline_hits-self.common_max, self.baseline_hits-self.common_min

    @property
    def recall_delta(self) -> float | None:
        return (self.candidate_hits-self.baseline_hits)/self.targets if self.targets else None

    def _add(self, a: SpatialCount, b: SpatialCount, shared: tuple[int, int]) -> None:
        self.images += 1
        self.targets += a.matched + a.missed
        self.baseline_hits += a.matched
        self.candidate_hits += b.matched
        self.baseline_offered += a.offered
        self.candidate_offered += b.offered
        self.baseline_omitted += a.omitted
        self.candidate_omitted += b.omitted
        self.common_min += shared[0]
        self.common_max += shared[1]
        self.baseline_unadjudicated += a.unadjudicated
        self.candidate_unadjudicated += b.unadjudicated
        if a.false_positives is not None and b.false_positives is not None:
            self.paired_exhaustive_images += 1
            self.baseline_fp_paired += a.false_positives
            self.candidate_fp_paired += b.false_positives


@dataclass(frozen=True, slots=True)
class Contrast:
    baseline: str
    budget: int
    min_iou: float
    provisional: int
    rejected: int
    total: dict[str, PairedCounts]
    groups: dict[str, dict[str, PairedCounts]]

    def leave_one_group_out(self, profile: str) -> dict[str, float | None]:
        """Paired recall change after removing each complete reviewed group."""
        overall = self.total[profile]
        result = {}
        for group, items in self.groups.items():
            part = items[profile]
            support = overall.targets-part.targets
            delta = (overall.candidate_hits-part.candidate_hits
                     - overall.baseline_hits+part.baseline_hits)
            result[group] = delta/support if support else None
        return result


def _common_range(left: list[list[int]], right: list[list[int]], a: int, b: int) -> tuple[int, int]:
    """Sharp overlap range over independent maximum-cardinality assignments."""
    if not a or not b:
        return 0, 0
    # Maximum distinct coverage is the rank of the concatenated proposals.
    lower = a + b - len(_maximum_matching(left + right))
    if lower == min(a, b):
        return lower, lower
    # For each target, choose no pair or one proposal from each side.
    # Bit positions 0..2 and 3..5 represent disjoint proposal pools.
    choices: dict[int, list[int]] = {}
    for i, neighbors in enumerate(left):
        for target in neighbors:
            choices.setdefault(target, []).append(1 << i)
    pairs: dict[int, list[int]] = {}
    for j, neighbors in enumerate(right):
        for target in neighbors:
            if target in choices:
                pairs.setdefault(target, []).extend(bit | (8 << j) for bit in choices[target])
    states = {0}
    for options in pairs.values():
        additions = {state | pair for state in states for pair in options if not state & pair}
        if any(state.bit_count() == 2*min(a, b) for state in additions):
            return lower, min(a, b)
        states.update(additions)
    return lower, max(s.bit_count() for s in states)//2


def _identifier(value: str) -> bool:
    return type(value) is str and 0 < len(value) <= 256


def compare_development(
    images: Iterable[DevelopmentImage], predictions: Iterable[RankedImage], *,
    profiles: tuple[str, ...], budget: int, min_iou: float,
) -> Contrast:
    """Score only reviewed images. Inputs must be authorized and pre-separated.

    Both streams are sorted by a unique local image key. The first profile is
    the baseline. This internal calculation cannot establish dataset rights,
    group independence, exact artifact identity or truth of review flags.
    """
    if (type(profiles) is not tuple or not 2 <= len(profiles) <= 8
            or not all(_identifier(s) for s in profiles) or len(set(profiles)) != len(profiles)
            or type(budget) is not int or not 1 <= budget <= 3
            or not _unit_number(min_iou) or not min_iou):
        raise ValueError('Invalid spatial contrast profile')

    def counters():
        return {name: PairedCounts() for name in profiles[1:]}

    total = counters()
    groups = {}
    provisional = rejected = 0
    previous = None
    source = iter(predictions)
    exhausted = object()
    row = next(source, exhausted)
    for image in images:
        if (type(image) is not DevelopmentImage or not _identifier(image.key)
                or not _identifier(image.group) or (previous is not None and image.key <= previous)
                or type(image.status) is not str
                or image.status not in ('reviewed', 'provisional', 'rejected')
                or type(image.exhaustive) is not bool):
            raise ValueError('Expected ordered development images')
        previous = image.key
        if row is not exhausted and (type(row) is not RankedImage or not _identifier(row.key)
                                     or row.key < image.key):
            raise ValueError('Unmatched or unordered predictions')
        if row is not exhausted and row.key == image.key:
            boxes = row.ranked
            if type(boxes) is not tuple or len(boxes) != len(profiles):
                raise ValueError('Inconsistent prediction profiles')
            row = next(source, exhausted)
        else:
            boxes = (None,)*len(profiles)
        if image.status != 'reviewed':
            provisional += image.status == 'provisional'
            rejected += image.status == 'rejected'
            continue
        if not image.targets and not image.exhaustive:
            raise ValueError('An unreviewed background is not a negative')
        if image.group not in groups:
            if len(groups) >= 10_000:
                raise ValueError('Too many groups')
            groups[image.group] = counters()
        counts = [spatial_curve(image.targets, ranked, budgets=(budget,),
                                min_iou=min_iou, exhaustive=image.exhaustive)[0]
                  for ranked in boxes]
        a = counts[0]
        baseline_edges = None
        for index, name in enumerate(profiles[1:], 1):
            b = counts[index]
            # When either side covers every target or none, the overlap
            # is determined without reconstructing the assignment graph.
            if not a.matched or not b.matched or not a.missed or not b.missed:
                shared = (min(a.matched, b.matched),)*2
            else:
                if baseline_edges is None:
                    baseline_edges = _box_adjacency(boxes[0][:budget], image.targets, min_iou)
                edges = _box_adjacency(boxes[index][:budget], image.targets, min_iou)
                shared = _common_range(baseline_edges, edges, a.matched, b.matched)
            total[name]._add(a, b, shared)
            groups[image.group][name]._add(a, b, shared)
    if previous is None or row is not exhausted:
        raise ValueError('Empty development inventory or extra prediction')
    return Contrast(profiles[0], budget, min_iou, provisional, rejected, total, groups)
