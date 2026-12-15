from dataclasses import replace
from fractions import Fraction

import pytest

from sanvic.offline_action_segments import OriginalTimeline, SegmentMap
from sanvic.temporal import Interval
from tools.action_dev_one import Block, Frame, Support, audit_support, check_native_clock


PTS = (2, 4, 6, 9, 10, 12, 14, 17, 18, 19, 21, 24)
DEV = OriginalTimeline("a"*64, "s", "g", "dev", PTS, 29, (
    Interval(2, 6), Interval(9, 12), Interval(14, 18), Interval(18, 24),
))


def block(first=0, end=12, endpoints=()):
    times = PTS[first:end]
    segment = SegmentMap(
        f"c{first}", DEV.sha256, ("c" if first else "b")*64, "s", "g", "dev",
        first, times, tuple(p-times[0] for p in times),
    )
    return Block(segment, tuple(
        Frame(i, PTS[i], "start" if i == first else "covered", True)
        for i in range(first, end)
    ), endpoints)


LEFT = block(0, 6, (4, 5))
RIGHT = block(6, 12, (10, 11))


def test_exposure_is_conserved_even_when_rows_have_partial_review():
    result = audit_support(DEV, (LEFT, RIGHT), max_gap_ns=3)
    assert result == Support(12, 0, 8, 4, 2, 17, 3, 2, 2, 5)
    assert result.rows + result.warmup + result.missing_digest == result.frames
    none = audit_support(replace(DEV, reviewed=()), (LEFT, RIGHT), max_gap_ns=3)
    assert none.rows == 4 and none.fully_reviewed_rows == none.reviewed_ns == 0


@pytest.mark.parametrize("spans", [
    (Interval(4, 7),), (Interval(5, 6),), (Interval(0, 2),),
    (Interval(10, 14),), (Interval(24, 29),),
])
def test_no_interpolation_through_unobserved_time(spans):
    with pytest.raises(ValueError):
        audit_support(replace(DEV, reviewed=spans), (LEFT, RIGHT), max_gap_ns=3)


@pytest.mark.parametrize("change,ends", [
    ({"edge": "reset"}, (4, 9, 10, 11)), ({"edge": "cut"}, (4, 9, 10, 11)),
    ({"edge": "uncovered"}, (4, 9, 10, 11)), ({"has_digest": False}, (4, 10, 11)),
])
def test_each_break_requires_a_new_history(change, ends):
    source = block(endpoints=ends)
    frames = list(source.frames)
    frames[5] = replace(frames[5], **change)
    part = replace(source, frames=tuple(frames))
    result = audit_support(DEV, (part,), max_gap_ns=3)
    # Both [14,21] and [17,24] have four reviewed transitions, even
    # though the review is split at 18. The earlier windows contain gaps.
    assert result.rows == len(ends) and result.fully_reviewed_rows == 2
    assert result.missing_digest == int("has_digest" in change)
    with pytest.raises(ValueError):
        audit_support(DEV, (replace(part, endpoints=(4, 5, *ends[1:])),), max_gap_ns=3)


def test_gaps_do_not_need_an_explicit_reset():
    assert audit_support(DEV, (block(),), max_gap_ns=2).rows == 0
    with pytest.raises(ValueError):
        audit_support(DEV, (LEFT, RIGHT), max_gap_ns=2)


@pytest.mark.parametrize("blocks", [
    (RIGHT, LEFT), (LEFT,), (LEFT, LEFT), (LEFT, replace(RIGHT, endpoints=(10,))),
    (LEFT, replace(RIGHT, endpoints=(10, 11, 12))),
    (LEFT, replace(RIGHT, endpoints=(11, 10))),
    (LEFT, replace(RIGHT, frames=(replace(RIGHT.frames[0], pts_ns=13), *RIGHT.frames[1:]))),
    (LEFT, replace(RIGHT, segment=replace(RIGHT.segment, group="other"))),
])
def test_incompatible_projection(blocks):
    with pytest.raises(ValueError):
        audit_support(DEV, blocks, max_gap_ns=3)


def test_other_partitions_are_not_admitted():
    other = replace(DEV, split="train")
    segment = replace(block().segment, split="train")
    with pytest.raises(ValueError):
        audit_support(other, (replace(block(endpoints=tuple(range(4, 12))), segment=segment),),
                      max_gap_ns=3)


def test_native_clock_uses_rational_rounding_and_exclusive_end():
    source = replace(DEV, pts_ns=(0, 41_666_667, 85_000_000), duration_ns=126_666_667,
                     reviewed=())
    record = dict(original_sha256=source.sha256, ticks=(0, 25, 51),
                  unit=Fraction(1, 600), end_tick=76)
    check_native_clock(source, **record)
    for bad in (dict(original_sha256="b"*64), dict(ticks=(0, 25)), dict(ticks=(False, 25, 51)),
                dict(ticks=(0, 25, 50)), dict(unit=1/600), dict(end_tick=75)):
        with pytest.raises(ValueError):
            check_native_clock(source, **(record | bad))
