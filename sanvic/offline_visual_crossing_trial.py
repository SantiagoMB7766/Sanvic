"""Offline clip decisions from linked visual intervals, not physical events."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .offline_chain_brackets import ChainBracket, _bracket_limits, _definite_side, _opposite_bracket

_MAX_SAMPLES = 4096
_MAX_NS = (1 << 63) - 1


@dataclass(frozen=True, slots=True)
class VisualSample:
    index: int
    timestamp_ns: int
    segment: int | None
    coordinate_mm: tuple[float, float] | None


@dataclass(frozen=True, slots=True)
class VisualTrialReport:
    outcome: Literal['crossing', 'no_crossing', 'abstain']
    reason: str
    samples: int
    observed: int
    ambiguous: int
    covered_ns: int
    span_ns: int
    bracket: ChainBracket | None


def visual_crossing_trial(
    samples: Iterable[VisualSample], *, boundary_mm: float, uncertainty_mm: float,
    max_gap_ns: int, max_span_ns: int, expected_samples: int, source_closed: bool,
) -> VisualTrialReport:
    """Consume one clip, preserving loss and timing; references are not inputs.

    A positive is a single conditional visual crossing in a complete linked
    clip. A negative requires every observed interval on one definite side.
    An indeterminate clip cannot emit a positive or negative. Coverage is
    only the span of adjacent observed pairs, not the terminal frame tail.
    Neither linkage nor supplied coordinate bounds are certified here.
    """
    if (type(expected_samples) is not int or not 1 <= expected_samples <= _MAX_SAMPLES
            or type(source_closed) is not bool):
        raise ValueError('Invalid trial extent')
    left, right = _bracket_limits(boundary_mm, uncertainty_mm, max_gap_ns, max_span_ns)
    count = observed = ambiguous = covered = span = changes = 0
    first_ns = previous = None
    first_side = side = 0
    last = candidate = None
    broken = False

    # Consume and validate every row, even after the verdict is unavailable.
    for row in samples:
        if (type(row) is not VisualSample or type(row.index) is not int
                or type(row.timestamp_ns) is not int or not 0 <= row.index <= _MAX_NS
                or not 0 <= row.timestamp_ns <= _MAX_NS
                or (row.coordinate_mm is None) != (row.segment is None)
                or (row.segment is not None and (type(row.segment) is not int or row.segment < 1))):
            raise ValueError('Invalid visual sample')
        if count >= expected_samples:
            raise ValueError('Too many visual samples')
        if previous is not None:
            gap = row.timestamp_ns - previous.timestamp_ns
            if row.index <= previous.index or gap < 0:
                raise ValueError('Invalid visual order')
            linked = (row.index == previous.index + 1 and 0 < gap <= max_gap_ns
                      and row.segment is not None and row.segment == previous.segment)
            if linked:
                covered += gap
            else:
                broken = True
        else:
            first_ns = row.timestamp_ns
            broken = row.index != 0
        span = row.timestamp_ns - first_ns
        count += 1
        previous = row
        if row.coordinate_mm is None:
            broken = True
            continue
        side = _definite_side(row.coordinate_mm, left, right)
        observed += 1
        if count == 1:
            first_side = side
        if side:
            current = row.index, row.timestamp_ns, side
            if last is not None and last[2] != side:
                changes += 1
                if changes == 1 and not broken:
                    candidate = _opposite_bracket(last, current, max_span_ns)
            last = current
        else:
            ambiguous += 1

    def report(outcome, reason, bracket=None):
        return VisualTrialReport(outcome, reason, count, observed, ambiguous, covered, span, bracket)

    if not source_closed or count != expected_samples or count < 2:
        return report('abstain', 'incomplete_clip')
    if broken:
        return report('abstain', 'discontinuous_clip')
    if changes == 1 and candidate is not None and first_side and side == -first_side:
        return report('crossing', 'conditional_visual_bracket', candidate)
    if changes == 0 and ambiguous == 0 and observed == count:
        return report('no_crossing', 'constant_definite_side')
    return report('abstain', 'ambiguous_or_multiple_crossings')
