"""DEV only: reconcile frozen exposure and indexed five-frame support, offline.

The custodian supplies authenticated projections, never labels, images or scores.
No inference, admission, adjudication or claim of independent review.
"""

from dataclasses import dataclass
from fractions import Fraction

from sanvic.offline_action_segments import (
    MAX_SEGMENTS, OriginalTimeline, SegmentMap, audit_action_segments,
)


@dataclass(frozen=True, slots=True)
class Frame:
    index: int
    pts_ns: int
    edge: str
    has_digest: bool


@dataclass(frozen=True, slots=True)
class Block:
    segment: SegmentMap
    frames: tuple[Frame, ...]
    # Absolute last-frame indices in the existing descriptor row order.
    endpoints: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Support:
    frames: int
    missing_digest: int
    warmup: int
    rows: int
    fully_reviewed_rows: int
    reviewed_ns: int
    censored_interior_ns: int
    seam_ns: int
    prefix_ns: int
    tail_ns: int


def check_native_clock(
    source: OriginalTimeline, *, original_sha256: str, ticks: tuple[int, ...],
    unit: Fraction, end_tick: int,
) -> None:
    """Cross-check a separately authenticated native record, not derivative ticks."""
    if (source.split != "dev" or original_sha256 != source.sha256
            or type(unit) is not Fraction or unit <= 0
            or type(ticks) is not tuple or len(ticks) != len(source.pts_ns)
            or type(end_tick) is not int):
        raise ValueError("Incompatible DEV clock identity or shape")
    scale = unit * 1_000_000_000
    previous = -1
    for tick, pts in zip(ticks, source.pts_ns, strict=True):
        if type(tick) is not int or tick <= previous or round(tick * scale) != pts:
            raise ValueError("Incompatible native PTS")
        previous = tick
    if end_tick <= previous or round(end_tick * scale) != source.duration_ns:
        raise ValueError("Incompatible native end")


def audit_support(
    source: OriginalTimeline, blocks: tuple[Block, ...], *, max_gap_ns: int,
) -> Support:
    """Check all cells and existing row ends, preserving the original denominator.

    Reviewed intervals are ordered, disjoint, PTS-aligned cells or runs thereof.
    A descriptor may exist over uncertain time. Count it, but distinguish whether
    all four transitions are reviewed. Never bridge a missing frame or a seam.
    """
    if (source.split != "dev" or type(blocks) is not tuple or not 1 <= len(blocks) <= MAX_SEGMENTS
            or type(max_gap_ns) is not int or max_gap_ns <= 0):
        raise ValueError("Expected bounded DEV support")
    audit, = audit_action_segments((source,), (b.segment for b in blocks))
    if audit.selected_frames != audit.original_frames or audit.standalone_unobserved_ns:
        raise ValueError("Missing frames or review outside segment interiors")

    intervals = iter(source.reviewed)
    span = next(intervals, None)
    cursor = missing = warmup = rows = complete = interior = 0
    for block in blocks:
        segment = block.segment
        pts = segment.original_pts_ns
        if (segment.first_index != cursor or type(block.frames) is not tuple
                or len(block.frames) != len(pts) or type(block.endpoints) is not tuple
                or len(block.endpoints) > len(pts)):
            raise ValueError("Invalid DEV block order or shape")
        interior += pts[-1] - pts[0]
        run = reviewed_run = row = 0
        for i, frame in enumerate(block.frames):
            edges = ("covered", "cut", "reset", "uncovered") if i else ("start",)
            if (type(frame) is not Frame or type(frame.index) is not int or frame.index != cursor
                    or type(frame.pts_ns) is not int or frame.pts_ns != pts[i]
                    or type(frame.has_digest) is not bool or frame.edge not in edges):
                raise ValueError("Incompatible DEV frame")
            cursor += 1
            reviewed = False
            if i:
                left, right = pts[i-1], pts[i]
                if span is not None and span.start_ns < right:
                    if span.start_ns > left or span.end_ns < right:
                        raise ValueError("Review boundary is not a PTS")
                    reviewed = True
                    if span.end_ns == right:
                        span = next(intervals, None)
            if frame.edge != "covered" or pts[i] - pts[i-1] > max_gap_ns:
                run = 0
            if not frame.has_digest:
                missing += 1
                run = reviewed_run = 0
                continue
            reviewed_run = reviewed_run + 1 if run and reviewed else 0
            run += 1
            if run < 5:
                warmup += 1
                continue
            if (row >= len(block.endpoints) or type(block.endpoints[row]) is not int
                    or block.endpoints[row] != frame.index):
                raise ValueError("Incompatible descriptor endpoint")
            row += 1
            complete += int(reviewed_run >= 4)
        if row != len(block.endpoints):
            raise ValueError("Surplus descriptor rows")
        rows += row
    return Support(
        cursor, missing, warmup, rows, complete, audit.reviewed_ns, interior-audit.reviewed_ns,
        sum(cell.duration_ns for cell in audit.boundaries),
        source.pts_ns[0], source.duration_ns-source.pts_ns[-1],
    )
