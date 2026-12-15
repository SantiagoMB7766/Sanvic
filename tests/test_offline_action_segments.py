from dataclasses import replace
from hashlib import sha256
from itertools import product

import pytest

from sanvic.offline_action_segments import (
    OriginalTimeline, SegmentMap, audit_action_segments,
)
from sanvic.temporal import Interval


def digest(text):
    return sha256(text.encode()).hexdigest()


def source(pts=(0, 3, 5, 9, 10, 14), duration=18, **kwargs):
    return OriginalTimeline(digest("original"), "s1", "g1", "test", pts, duration,
                            (Interval(pts[0], duration),), **kwargs)


def segment(src, first, end, clip="c1"):
    pts = src.pts_ns[first:end]
    return SegmentMap(clip, src.sha256, digest(clip), src.session, src.group, src.split,
                      first, pts, tuple(t-pts[0] for t in pts))


def test_adjacent_segments_keep_seam_and_tail_exposure():
    src = source()
    report, = audit_action_segments((src,), (segment(src, 0, 3), segment(src, 3, 6, "c2")))
    assert (report.reviewed_ns, report.within_segment_ns, report.boundary_ns,
            report.unrepresented_ns) == (18, 10, 4, 4)
    assert report.boundaries == (Interval(5, 9),)
    assert report.standalone_unobserved_ns == 8
    assert report.selected_frames == report.original_frames == 6


def test_absolute_integer_time_over_2pow53_without_float_retiming():
    start = 2**53+1
    src = source(tuple(start+t for t in (0, 3, 5, 9, 10, 14)), start+18)
    one, = audit_action_segments((src,), (segment(src, 0, 6),))
    two, = audit_action_segments((src,), (segment(src, 0, 3), segment(src, 3, 6, "c2")))
    assert one.reviewed_ns == two.reviewed_ns == 18
    assert one.within_segment_ns == two.within_segment_ns+two.boundary_ns == 14
    assert two.boundaries == (Interval(start+5, start+9),)
    bad = replace(segment(src, 0, 3), original_pts_ns=(start, start+3, start+6),
                  local_pts_ns=(0, 3, 6))
    with pytest.raises(ValueError, match="original timeline"):
        audit_action_segments((src,), (bad,))


def test_gap_and_unselected_original_remain_in_denominator():
    src = source()
    report, = audit_action_segments((src,), (segment(src, 0, 2), segment(src, 4, 6, "c2")))
    assert (report.within_segment_ns, report.boundary_ns, report.unrepresented_ns) == (7, 0, 11)
    empty, = audit_action_segments((src,), ())
    assert empty.reviewed_ns == empty.unrepresented_ns == 18
    assert empty.within_segment_ns == empty.boundary_ns == 0


def test_partial_review_and_unknown_regions_never_filled():
    src = replace(source(), reviewed=(Interval(1, 4), Interval(7, 10), Interval(15, 17)))
    report, = audit_action_segments((src,), (segment(src, 0, 3), segment(src, 3, 6, "c2")))
    assert (report.reviewed_ns, report.within_segment_ns, report.boundary_ns,
            report.unrepresented_ns) == (8, 4, 2, 2)


@pytest.mark.parametrize("first,end", [(0, 2), (1, 3), (2, 4), (0, 6)])
def test_overlapping_original_frames_rejected(first, end):
    src = source()
    with pytest.raises(ValueError, match="Overlapping"):
        audit_action_segments((src,), (segment(src, 0, 3), segment(src, first, end, "c2")))


@pytest.mark.parametrize("field,value", [("session", "s2"), ("group", "g2"), ("split", "train")])
def test_same_original_cannot_claim_different_owner(field, value):
    src = source()
    with pytest.raises(ValueError, match="ownership"):
        audit_action_segments((src,), (replace(segment(src, 0, 3), **{field: value}),))


@pytest.mark.parametrize("field", ["session", "group"])
def test_related_sources_cannot_cross_splits(field):
    src = source()
    other = replace(src, sha256=digest("other"), split="train", session="s2", group="g2")
    other = replace(other, **{field: getattr(src, field)})
    with pytest.raises(ValueError, match="partitions"):
        audit_action_segments((src, other), ())


def test_ids_and_derivatives_unique_globally():
    src = source()
    a, b = segment(src, 0, 3), segment(src, 3, 6, "c2")
    for bad in (replace(b, clip=a.clip), replace(b, sha256=a.sha256)):
        with pytest.raises(ValueError, match="Duplicate segment"):
            audit_action_segments((src,), (a, bad))
    with pytest.raises(ValueError, match="Duplicate or invalid original"):
        audit_action_segments((src, src), ())
    with pytest.raises(ValueError, match="Unknown original"):
        audit_action_segments((src,), (replace(a, original_sha256=digest("absent")),))


def test_a_derivative_cannot_alias_another_original():
    src = source()
    other = replace(src, sha256=digest("other"))
    with pytest.raises(ValueError, match="aliases"):
        audit_action_segments((src, other), (replace(segment(src, 0, 3), sha256=other.sha256),))


def test_retiming_repetition_and_wrong_slice_rejected():
    src = source()
    seg = segment(src, 0, 3)
    with pytest.raises(ValueError, match="Retimed"):
        replace(seg, local_pts_ns=(0, 3, 6))
    with pytest.raises(ValueError, match="timestamps"):
        replace(seg, local_pts_ns=(0, 3, 3))
    with pytest.raises(ValueError, match="original timeline"):
        audit_action_segments((src,), (replace(seg, first_index=1),))


@pytest.mark.parametrize("kwargs", [
    {"duration_ns": True}, {"duration_ns": 14}, {"pts_ns": (0, 3, True)},
    {"pts_ns": ()}, {"reviewed": (Interval(0, 5), Interval(4, 6))},
    {"reviewed": (Interval(0, 19),)}, {"group": "private name"},
])
def test_invalid_original_inputs(kwargs):
    with pytest.raises(ValueError):
        replace(source(), **kwargs)


def test_unordered_segments_sorted_without_changing_original_time():
    src = source()
    a, b = segment(src, 0, 3), segment(src, 3, 6, "c2")
    assert audit_action_segments((src,), (a, b)) == audit_action_segments((src,), (b, a))


def test_every_selection_and_review_against_discrete_set_oracle():
    # 3^5 owner choices: omitted, segment A, segment B. Reject non-contiguous
    # ownership; enumerate all 2^6 reviewed time cells independently of segments.
    pts = (0, 1, 3, 4, 6)
    total_cases = 0
    for owners in product(range(3), repeat=len(pts)):
        groups = [[i for i, owner in enumerate(owners) if owner == k] for k in (1, 2)]
        if any(g and g != list(range(g[0], g[-1]+1)) for g in groups):
            continue
        for reviewed_bits in product((False, True), repeat=6):
            review = {i for i, flag in enumerate(reviewed_bits) if flag}
            src = replace(source(pts, 7), reviewed=tuple(Interval(i, i+1) for i in sorted(review)))
            segs = tuple(segment(src, g[0], g[-1]+1, f"c{k}")
                         for k, g in enumerate(groups) if g)
            report, = audit_action_segments((src,), segs)
            inside, seam = set(), set()
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                if owners[i] and owners[i] == owners[i+1]:
                    inside.update(range(a, b))
                elif owners[i] and owners[i+1]:
                    seam.update(range(a, b))
            expected = (len(review), len(review & inside), len(review & seam),
                        len(review-inside-seam))
            assert (report.reviewed_ns, report.within_segment_ns,
                    report.boundary_ns, report.unrepresented_ns) == expected
            total_cases += 1
    assert total_cases == 6464


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("has_segment", [False, True])
def test_one_session_cannot_claim_independent_groups(reverse, has_segment):
    src = source()
    other = replace(src, sha256=digest("other"), group="g2")
    originals = (other, src) if reverse else (src, other)
    segments = (segment(src, 0, 3),) if has_segment else ()
    with pytest.raises(ValueError, match="session.*groups"):
        audit_action_segments(originals, segments)


@pytest.mark.parametrize("session,group", [("s1", "g1"), ("s2", "g1"), ("s2", "g2")])
def test_compatible_session_group_ownership_preserves_exposure(session, group):
    src = source()
    other = replace(src, sha256=digest("other"), session=session, group=group)
    reports = audit_action_segments((src, other), ())
    assert len(reports) == 2
    assert sum(report.reviewed_ns for report in reports) == 36
    assert all(report.unrepresented_ns == 18 for report in reports)


def test_single_original_pts_remains_valid():
    src = source((2**53+1,), 2**53+2)
    report, = audit_action_segments((src,), (segment(src, 0, 1),))
    assert report.selected_frames == 1
    assert report.within_segment_ns == 0
    assert report.unrepresented_ns == 1


@pytest.mark.parametrize("local_start", [0, 2**53+101, 2**63-20])
def test_constant_clock_offset_at_integer_limits(local_start):
    start = 2**53+1
    pts = (start, start+3, start+5, start+9)
    src = source(pts, start+10)
    local = tuple(local_start+t-start for t in pts)
    seg = replace(segment(src, 0, 4), local_pts_ns=local)
    report, = audit_action_segments((src,), (seg,))
    assert (report.selected_frames, report.within_segment_ns, report.unrepresented_ns) == (4, 9, 1)
    with pytest.raises(ValueError, match="Retimed"):
        replace(seg, local_pts_ns=(*local[:-1], local[-1]+1))


@pytest.mark.parametrize("bad", [(-1,), (2**63,), (0, 0), (1, 0),
                                 (0, True), (0, 1.0), (0, 1, -1), [0, 1]])
def test_invalid_pts_in_either_clock_rejected(bad):
    seg = segment(source(), 0, 3)
    for field in ("original_pts_ns", "local_pts_ns"):
        with pytest.raises(ValueError, match="timestamps"):
            replace(seg, **{field: bad})
