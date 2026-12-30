"""Private, optional projection of seed-compatible geometry, never physical evidence."""

from bisect import bisect_left
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

from sanvic.offline_bottle_tracking import PartialSupport, TrackingProfile
from sanvic.temporal import ObservationRef
from tools.visual_delivery import ArchiveProfile, Witness


_SIDES = frozenset(("left", "right", "top", "bottom"))
_PROFILE = TrackingProfile()


def _points_valid(points, width, height):
    if (type(points) is not tuple or len(points) != 4
            or any(type(p) is not tuple or len(p) != 2 for p in points)
            or any(type(v) not in (int, float) or not isfinite(v) for p in points for v in p)
            or any(not (0 <= x < width and 0 <= y < height) for x, y in points)):
        return False
    # The source supplies four ordered pixel-centre vertices of a region.
    # Reject degenerate, reversed and self-intersecting polygons.
    for i, a in enumerate(points):
        b, c = points[(i+1) % 4], points[(i+2) % 4]
        if (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0]) <= 0:
            return False
    return True


@dataclass(frozen=True, slots=True)
class PartialReview:
    """Trusted, in-memory binding; never construct from a client payload."""

    archive: ArchiveProfile
    witness: Witness
    reviewer: str
    regions: tuple[PartialSupport, ...]
    permitted: Callable[[], bool]

    def __post_init__(self):
        if (type(self.archive) is not ArchiveProfile or type(self.witness) is not Witness
                or type(self.reviewer) is not str or not self.reviewer
                or type(self.regions) is not tuple or not callable(self.permitted)):
            raise ValueError("Invalid partial review binding")
        schedule = self.archive.expected_ns
        width, height = self.archive.projection.grid_size
        if not 2 <= len(schedule) <= 4096 or len(self.regions) > len(schedule):
            raise ValueError("Invalid partial review agenda")
        previous = -1
        for region in self.regions:
            if type(region) is not PartialSupport or type(region.ref) is not ObservationRef:
                raise ValueError("Invalid partial region")
            index = region.ref.frame_index
            if (not previous < index < len(schedule) or region.ref.session_id != self.archive.clip
                    or region.ref.timestamp_ns != schedule[index]
                    or type(region.side) is not str or region.side not in _SIDES
                    or not _points_valid(region.corners, width, height)
                    or type(region.min_ncc) not in (int, float)
                    or not _PROFILE.min_ncc <= region.min_ncc <= 1
                    or type(region.separation) not in (int, float)
                    or not _PROFILE.min_separation <= region.separation <= 2):
                raise ValueError("Partial region differs from admitted schedule or geometry")
            previous = index

    def allows(self, witness: Witness, reviewer: str) -> bool:
        try:
            return (self.witness == witness and self.reviewer == reviewer
                    and self.permitted() is True)
        except Exception:
            return False

    def annotate(self, page: dict) -> None:
        """Attach only the sparse regions in a previously verified page."""
        if self.permitted() is not True:
            raise PermissionError("Partial review withdrawn")
        schedule = self.archive.expected_ns
        width, height = self.archive.projection.grid_size
        start, stop = page["start"], page["stop"]
        if (page["total_frames"] != len(schedule)
                or page["grid"] != dict(width=width, height=height)
                or not 0 <= start < stop <= len(schedule)
                or len(page["frames"]) != stop-start
                or "partial_diagnostics" in page):
            raise ValueError("Partial review page mismatch")
        pos = bisect_left(self.regions, start, key=lambda row: row.ref.frame_index)
        pending = []
        for index, frame in enumerate(page["frames"], start):
            if (frame["index"] != index or frame["ns"] != str(schedule[index])
                    or frame["pts"] != str(self.archive.native_pts[index])
                    or "partial_lab" in frame):
                raise ValueError("Partial review clock mismatch")
            if pos < len(self.regions) and self.regions[pos].ref.frame_index == index:
                region = self.regions[pos]
                pending.append((frame, dict(side=region.side, corners=region.corners,
                                            min_ncc=region.min_ncc, separation=region.separation)))
                pos += 1
        if self.permitted() is not True:
            raise PermissionError("Partial review withdrawn")
        page["partial_diagnostics"] = True
        for frame, detail in pending:
            frame["partial_lab"] = detail


def partial_observer(archive: ArchiveProfile, *, attempt: str, reviewer: str,
                     review_allowed: Callable[[], bool], retain: Callable[[PartialReview], None]):
    """Use only as run_local_archive(committed_partials=...). One attempt.

    Capture permission must authorize temporary geometry retention. A separate
    review gate is bound by the trusted host to this exact operation.
    """
    if (type(archive) is not ArchiveProfile or type(attempt) is not str or not attempt
            or type(reviewer) is not str or not reviewer
            or not callable(review_allowed) or not callable(retain)):
        raise ValueError("Invalid partial observer binding")
    used = False

    def committed(actual: ArchiveProfile, witness: Witness, regions: tuple,
                  closed: bool, permitted: Callable[[], bool]) -> None:
        nonlocal used
        if (used or actual is not archive or type(witness) is not Witness
                or witness.attempt != attempt or closed is not True):
            raise ValueError("Invalid partial attempt")
        used = True
        if permitted() is not True:
            raise PermissionError("Partial capture withdrawn")
        result = PartialReview(archive, witness, reviewer, regions, review_allowed)
        if permitted() is not True:
            raise PermissionError("Partial capture withdrawn")
        retain(result)

    return committed
