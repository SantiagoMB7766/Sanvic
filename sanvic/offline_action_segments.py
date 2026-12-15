"""Independent segment accounting in the original clock, without reading media.

This is an offline audit, not an admission gate for the DINO/annotation tools.
Caller supplies authorized identities and independently reviewed exposure.
Neither hashes nor adjacent frames establish physical continuity or consent.
"""

from collections.abc import Iterable
from dataclasses import dataclass
import re

from .temporal import Interval, MAX_NS


MAX_FRAMES = 1_000_000
MAX_SEGMENTS = 4096


def _id(value: str) -> bool:
    return type(value) is str and re.fullmatch(r"[a-z0-9]{1,32}", value) is not None


def _digest(value: str) -> bool:
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _times(values: tuple[int, ...]) -> None:
    if type(values) is not tuple or not 1 <= len(values) <= MAX_FRAMES:
        raise ValueError("Invalid original-clock timestamps")
    previous = -1
    for t in values:
        if type(t) is not int or not previous < t <= MAX_NS:
            raise ValueError("Invalid original-clock timestamps")
        previous = t


@dataclass(frozen=True, slots=True)
class OriginalTimeline:
    sha256: str
    session: str
    group: str
    split: str
    pts_ns: tuple[int, ...]
    duration_ns: int
    reviewed: tuple[Interval, ...]

    def __post_init__(self) -> None:
        if (not _digest(self.sha256) or not _id(self.session) or not _id(self.group)
                or self.split not in ("train", "dev", "test")):
            raise ValueError("Invalid original identity")
        _times(self.pts_ns)
        if (type(self.duration_ns) is not int
                or not self.pts_ns[-1] < self.duration_ns <= MAX_NS
                or type(self.reviewed) is not tuple or len(self.reviewed) > MAX_FRAMES):
            raise ValueError("Invalid exposure bounds")
        previous = 0
        for span in self.reviewed:
            if (type(span) is not Interval or span.start_ns < previous
                    or span.end_ns > self.duration_ns):
                raise ValueError("Invalid reviewed exposure")
            previous = span.end_ns


@dataclass(frozen=True, slots=True)
class SegmentMap:
    clip: str
    original_sha256: str
    sha256: str
    session: str
    group: str
    split: str
    first_index: int
    original_pts_ns: tuple[int, ...]
    local_pts_ns: tuple[int, ...]

    def __post_init__(self) -> None:
        if (not _id(self.clip) or not _digest(self.original_sha256)
                or not _digest(self.sha256) or not _id(self.session) or not _id(self.group)
                or self.split not in ("train", "dev", "test")
                or type(self.first_index) is not int or not 0 <= self.first_index < MAX_FRAMES):
            raise ValueError("Invalid segment identity")
        _times(self.original_pts_ns)
        _times(self.local_pts_ns)
        # Both clocks contain validated integers: their exact offset must
        # remain constant, even when either origin exceeds float precision.
        offset = self.original_pts_ns[0] - self.local_pts_ns[0]
        if (len(self.original_pts_ns) != len(self.local_pts_ns)
                or any(a-b != offset for a, b in zip(self.original_pts_ns, self.local_pts_ns))):
            raise ValueError("Retimed or incompatible segment")


@dataclass(frozen=True, slots=True)
class SegmentExposure:
    original_sha256: str
    selected_frames: int
    original_frames: int
    reviewed_ns: int
    within_segment_ns: int
    boundary_ns: int
    unrepresented_ns: int
    # Original-clock cells between adjacent segments. No continuity is implied.
    boundaries: tuple[Interval, ...]

    @property
    def standalone_unobserved_ns(self) -> int:
        """Exposure lost if every segment is evaluated independently."""
        return self.boundary_ns + self.unrepresented_ns


def _measure(reviewed: tuple[Interval, ...], windows: list[Interval]) -> int:
    """Intersect two sorted disjoint lists once, without per-frame masks."""
    i = j = total = 0
    while i < len(reviewed) and j < len(windows):
        a, b = reviewed[i], windows[j]
        total += max(0, min(a.end_ns, b.end_ns) - max(a.start_ns, b.start_ns))
        if a.end_ns <= b.end_ns:
            i += 1
        if b.end_ns <= a.end_ns:
            j += 1
    return total


def audit_action_segments(
    originals: Iterable[OriginalTimeline], segments: Iterable[SegmentMap],
) -> tuple[SegmentExposure, ...]:
    """Check maps/split isolation and conserve every reviewed nanosecond.

    Frames of a source may occur in at most one segment. Each segment must
    map a contiguous slice of the full original timeline exactly, including
    irregular timestamps. Reports include originals with no selected segment.
    Tail exposure beyond the last observed PTS remains unrepresented; duration
    never supplies a closing observation. References/predictions are not read.
    Time O(F + S log S + R); auxiliary storage O(S), apart from input/results.
    """
    sources: dict[str, OriginalTimeline] = {}
    owners: dict[tuple[str, str], str] = {}
    session_groups: dict[str, str] = {}
    frame_budget = 0
    for source in originals:
        if type(source) is not OriginalTimeline or source.sha256 in sources:
            raise ValueError("Duplicate or invalid original")
        frame_budget += len(source.pts_ns)
        if len(sources) >= MAX_SEGMENTS or frame_budget > MAX_FRAMES:
            raise ValueError("Original budget exceeded")
        for kind, value in (("session", source.session), ("group", source.group)):
            if owners.setdefault((kind, value), source.split) != source.split:
                raise ValueError("Related sources cross partitions")
        if session_groups.setdefault(source.session, source.group) != source.group:
            raise ValueError("Same session declared in different groups")
        sources[source.sha256] = source
    if not sources:
        raise ValueError("Original timeline required")
    by_source: dict[str, list[SegmentMap]] = {key: [] for key in sources}
    seen_clips: set[str] = set()
    seen_bytes: set[str] = set()
    selected_budget = 0
    for segment in segments:
        if type(segment) is not SegmentMap or segment.original_sha256 not in sources:
            raise ValueError("Unknown original")
        if (len(seen_clips) >= MAX_SEGMENTS or segment.clip in seen_clips
                or segment.sha256 in seen_bytes):
            raise ValueError("Duplicate segment or segment budget exceeded")
        seen_clips.add(segment.clip)
        seen_bytes.add(segment.sha256)
        source = sources[segment.original_sha256]
        if (segment.session, segment.group, segment.split) != (
                source.session, source.group, source.split):
            raise ValueError("Incompatible source ownership")
        if segment.sha256 in sources and segment.sha256 != source.sha256:
            raise ValueError("Derivative aliases another original")
        first = segment.first_index
        end = first + len(segment.original_pts_ns)
        selected_budget += end-first
        if selected_budget > MAX_FRAMES:
            raise ValueError("Segment frame budget exceeded")
        if (end > len(source.pts_ns)
                or any(t != source.pts_ns[first+i]
                       for i, t in enumerate(segment.original_pts_ns))):
            raise ValueError("Segment does not match original timeline")
        by_source[source.sha256].append(segment)
    reports = []
    for key, source in sources.items():
        ordered = sorted(by_source[key], key=lambda s: s.first_index)
        windows: list[Interval] = []
        boundaries: list[Interval] = []
        previous_end: int | None = None
        selected = 0
        for segment in ordered:
            first = segment.first_index
            end = first+len(segment.original_pts_ns)
            if previous_end is not None:
                if first < previous_end:
                    raise ValueError("Overlapping segments of an original")
                if first == previous_end:
                    boundaries.append(Interval(source.pts_ns[first-1], source.pts_ns[first]))
            if end-first > 1:
                windows.append(Interval(source.pts_ns[first], source.pts_ns[end-1]))
            previous_end = end
            selected += end-first
        reviewed = sum(span.duration_ns for span in source.reviewed)
        within = _measure(source.reviewed, windows)
        boundary = _measure(source.reviewed, boundaries)
        reports.append(SegmentExposure(key, selected, len(source.pts_ns), reviewed,
                                       within, boundary, reviewed-within-boundary,
                                       tuple(boundaries)))
    return tuple(reports)
