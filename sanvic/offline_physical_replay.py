"""Offline replay of image-plane hypotheses, never a physical event or HTTP input."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite
from time import perf_counter_ns

import numpy as np

from .offline_color_geometry import project_color


@dataclass(frozen=True, slots=True)
class ReplayRow:
    index: int
    timestamp_ns: int
    bounds: tuple[float, float] | None
    area_px: int | None
    reason: str
    side: str
    adjacent_hypothesis: bool
    duration_ns: int


@dataclass(frozen=True, slots=True)
class ReplayReport:
    rows: tuple[ReplayRow, ...]
    complete: bool
    reason: str
    image_coverage_ns: int
    image_bracket: tuple[int, int, int] | None


def _bracket(rows: list[ReplayRow], max_crossing_ns: int) -> tuple[int, int, int] | None:
    # Only a descriptive image bracket, not an OfflineCrossing event.
    start = touch = None
    candidates = []
    for i, row in enumerate(rows):
        if row.side in ('positive', 'negative'):
            if start is not None and row.side != rows[start].side:
                if touch is not None and row.timestamp_ns - rows[start].timestamp_ns <= max_crossing_ns:
                    candidates.append((start, touch, i))
                else:
                    return None
            start, touch = i, None
        elif row.side == 'straddling' and start is not None and touch is None:
            touch = i
    return candidates[0] if len(candidates) == 1 else None


def replay_image_geometry(
    observations: Iterable[tuple[int, np.ndarray]], *, expected_ns: tuple[int, ...],
    geometry: dict, margin: float, max_gap_ns: int, max_crossing_ns: int,
    max_step_px: float, min_area_ratio: float,
) -> ReplayReport:
    """Consume a preflighted video-position sequence, at most 256 observations.

    Expected timestamps check schedule integrity only; they are not labels.
    Adjacent hypotheses use displacement and area, not verified identity.
    The source is borrowed; no frame is retained in the report. An exhausted
    stream is not a certified decoder EOF. No physical coverage or event.
    """
    if (type(expected_ns) is not tuple or not 1 <= len(expected_ns) <= 256
            or any(type(t) is not int or not 0 <= t <= 2**63-1 for t in expected_ns)
            or expected_ns[0] != 0
            or any(b <= a for a, b in zip(expected_ns, expected_ns[1:]))
            or type(geometry) is not dict
            or type(max_gap_ns) is not int or not 0 < max_gap_ns <= 2**63-1
            or type(max_crossing_ns) is not int or not 0 < max_crossing_ns <= 2**63-1
            or type(margin) not in (int, float) or not 0 <= margin < 1
            or type(max_step_px) not in (int, float) or not 0 < max_step_px <= 32
            or type(min_area_ratio) not in (int, float) or not 0 < min_area_ratio <= 1):
        raise ValueError('Invalid replay profile')
    scale = geometry.get('scale_px')
    if type(scale) not in (int, float) or not isfinite(scale) or scale <= 0:
        raise ValueError('Invalid geometry scale')
    rows: list[ReplayRow] = []
    coverage = 0
    failure = None
    interrupted = False
    source = iter(observations)
    try:
        while True:
            try:
                timestamp, frame = next(source)
            except StopIteration:
                break
            except Exception:
                failure = 'source_failed'
                break
            try:
                i = len(rows)
                if i == len(expected_ns):
                    failure = 'extra_observation'
                    break
                if type(timestamp) is not int or timestamp != expected_ns[i]:
                    failure = 'timestamp_mismatch'
                    break
                tick = perf_counter_ns()
                g = project_color(frame, **geometry)
                previous = rows[-1] if rows else None
                side, adjacent = 'unknown', False
                if g.bounds is not None:
                    lo, hi = g.bounds
                    side = ('negative' if hi < -margin else 'positive' if lo > margin
                            else 'straddling' if lo <= 0 <= hi else 'margin')
                    if previous is not None and previous.bounds is not None:
                        old_lo, old_hi = previous.bounds
                        step = abs((lo+hi-old_lo-old_hi)*scale/2)
                        ratio = min(g.area_px, previous.area_px)/max(g.area_px, previous.area_px)
                        adjacent = (timestamp - previous.timestamp_ns <= max_gap_ns
                                    and step <= max_step_px and ratio >= min_area_ratio
                                    and min(hi, old_hi) > max(lo, old_lo))
                if adjacent:
                    coverage += timestamp - previous.timestamp_ns
                if g.bounds is None or (i > 0 and not adjacent):
                    interrupted = True
                rows.append(ReplayRow(i, timestamp, g.bounds, g.area_px, g.reason,
                                      side, adjacent, perf_counter_ns()-tick))
            finally:
                del frame
    finally:
        close = getattr(source, 'close', None)
        if close is not None:
            close()
    complete = failure is None and len(rows) == len(expected_ns)
    bracket = _bracket(rows, max_crossing_ns) if complete and not interrupted else None
    reason = (failure or ('count_mismatch' if not complete else None)
              or ('interrupted_image_geometry' if interrupted else None)
              or ('image_bracket_only' if bracket is not None else 'no_unique_image_bracket'))
    return ReplayReport(tuple(rows), complete, reason, coverage, bracket)


@dataclass(frozen=True, slots=True)
class ReferenceAgreement:
    known: int
    unknown: int
    matches: int
    disagreements: int
    omissions: int
    bracket_status: str


def compare_image_reference(report: ReplayReport, labels: tuple[str, ...]) -> ReferenceAgreement:
    """Score manual image-plane labels AFTER replay, never as predictions.

    Unknown labels do not establish absence or continuity. Missing predictions
    count as omissions on known labels, including an unprocessed tail. A
    consistent bracket is not physical contact, identity or calibrated error.
    """
    allowed = ('positive', 'negative', 'straddling', 'unknown')
    if (type(report) is not ReplayReport or type(labels) is not tuple
            or not 1 <= len(labels) <= 256
            or any(type(label) is not str or label not in allowed for label in labels)
            or len(report.rows) > len(labels)
            or (report.complete and len(report.rows) != len(labels))
            or any(row.index != i for i, row in enumerate(report.rows))):
        raise ValueError('Invalid image reference')
    matches = disagreements = omissions = unknown = 0
    runs: list[tuple[str, int, int]] = []
    for i, label in enumerate(labels):
        if label == 'unknown':
            unknown += 1
            continue
        if runs and runs[-1][0] == label:
            runs[-1] = (label, runs[-1][1], i)
        else:
            runs.append((label, i, i))
        bounds = report.rows[i].bounds if i < len(report.rows) else None
        if bounds is None:
            omissions += 1
            continue
        lo, hi = bounds
        predicted = 'positive' if lo > 0 else 'negative' if hi < 0 else 'straddling'
        if predicted == label:
            matches += 1
        else:
            disagreements += 1
    status = 'not_established'
    pattern = tuple(run[0] for run in runs)
    if pattern in (('positive', 'straddling', 'negative'),
                   ('negative', 'straddling', 'positive')):
        status = 'inconsistent'
        if report.complete and report.image_bracket is not None:
            start, touch, end = report.image_bracket
            if (0 <= start < touch < end < len(report.rows)
                    and report.rows[start].side == pattern[0]
                    and report.rows[end].side == pattern[2]
                    and start <= runs[0][2] and end >= runs[2][1]):
                status = 'consistent'
    elif unknown == 0 and pattern in (('positive',), ('negative',)):
        status = 'no_crossing_observed' if report.image_bracket is None else 'unexpected_bracket'
    return ReferenceAgreement(len(labels)-unknown, unknown, matches, disagreements, omissions, status)
