"""Private DEV only. Conditional height from an independently calibrated vertical."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
import re

from sanvic.temporal import ObservationRef, SessionClock
from tools.contact_review import ContactReview, contact_observer
from tools.contact_transition_lab import GapWitness, Profile
from tools.visual_crossing_execute import ArchiveProfile

Bounds = tuple[int, int]


def _bounds(pair: Bounds) -> None:
    if (type(pair) is not tuple or len(pair) != 2
            or any(type(v) is not int or abs(v) > 2**53-1 for v in pair)
            or pair[0] > pair[1]):
        raise ValueError("Invalid measurement interval")


@dataclass(frozen=True, slots=True)
class Vertical:
    """Downward image ordinates in millipixels, surveyed height in micrometres."""
    table: Bounds
    marker: Bounds
    vanishing: Bounds
    height_um: Bounds

    def __post_init__(self):
        for pair in (self.table, self.marker, self.vanishing, self.height_um):
            _bounds(pair)
        if self.marker[1] >= self.table[0] or self.height_um[0] <= 0:
            raise ValueError("Degenerate vertical reference")


def gap_bounds(vertical: Vertical, visible: Bounds, hidden_um: int | None) -> Bounds | None:
    """Bound the lowest point, allowing a downward offset below the visible point."""
    if type(vertical) is not Vertical:
        raise ValueError("Missing vertical reference")
    _bounds(visible)
    if hidden_um is None:
        return None
    if type(hidden_um) is not int or not 0 <= hidden_um < 2**53:
        raise ValueError("Invalid hidden extent")
    t, m, v = vertical.table, vertical.marker, vertical.vanishing
    # The complete ray interval must stay on one side of the projective pole.
    if not (v[1] < min(m[0], visible[0]) or v[0] > max(t[1], visible[1])):
        return None
    low = high = None
    # Separately linear-fractional on a pole-free box. Round only at the end.
    endpoints = (tuple(dict.fromkeys(pair)) for pair in (t, m, v, visible, vertical.height_um))
    for table, marker, pole, point, height in product(*endpoints):
        numerator = height * (table-point) * (marker-pole)
        denominator = (table-marker) * (point-pole)
        lower = numerator // denominator
        upper = -((-numerator) // denominator)
        low = lower if low is None else min(low, lower)
        high = upper if high is None else max(high, upper)
    return low-hidden_um, high


@dataclass(frozen=True, slots=True)
class Reading:
    """Host-supplied evidence. Neither tracking nor calibration proves support."""
    ref: ObservationRef
    pts: int
    segment: int
    vertical: Vertical
    visible: Bounds
    hidden_um: int | None
    supported: bool | None
    geometry_verified: bool
    continuity_verified: bool


def projective_contact_observer(
    archive: ArchiveProfile, clock: SessionClock, profile: Profile, *,
    attempt: str, source_sha256: str, readings: tuple[Reading | None, ...],
    evaluate_allowed: Callable[[], bool], reviewer: str,
    review_allowed: Callable[[], bool], retain: Callable[[ContactReview], None],
) -> Callable:
    """Bind the host's immutable measurement schedule to one mobile capture."""
    if evaluate_allowed() is not True:
        raise PermissionError("Measurement unavailable")
    if (archive.mobile is not True or type(source_sha256) is not str
            or not re.fullmatch("[0-9a-f]{64}", source_sha256) or source_sha256 != archive.sha256
            or type(attempt) is not str or not re.fullmatch("[0-9a-f]{64}", attempt)
            or type(readings) is not tuple or len(readings) != len(archive.native_pts)):
        raise ValueError("Invalid measurement source")
    archive.clock_hz()
    limit = (archive.coded_size[1]-1)*1000
    witnesses = {}
    for i, reading in enumerate(readings):
        if reading is None:
            continue
        if evaluate_allowed() is not True:
            raise PermissionError("Measurement withdrawn")
        if (type(reading) is not Reading or type(reading.ref) is not ObservationRef
                or reading.ref != ObservationRef(archive.clip, archive.expected_ns[i], i)
                or type(reading.pts) is not int or reading.pts != archive.native_pts[i]
                or type(reading.segment) is not int or reading.segment <= 0
                or type(reading.geometry_verified) is not bool
                or type(reading.continuity_verified) is not bool
                or (reading.supported is not None and type(reading.supported) is not bool)):
            raise ValueError("Unbound measurement")
        bounds = gap_bounds(reading.vertical, reading.visible, reading.hidden_um)
        if any(lo < 0 or hi > limit for lo, hi in (
                reading.vertical.table, reading.vertical.marker, reading.visible)):
            raise ValueError("Measurement outside native image")
        witnesses[i] = GapWitness(reading.ref, reading.segment, bounds, reading.supported,
                                  reading.geometry_verified, reading.continuity_verified)
    if evaluate_allowed() is not True:
        raise PermissionError("Measurement withdrawn")

    def provider(track):
        # The existing observer checks the exact segment and native reference.
        return witnesses.get(track.ref.frame_index)

    return contact_observer(archive, clock, profile, attempt=attempt, provider=provider,
                            evaluate_allowed=evaluate_allowed, reviewer=reviewer,
                            review_allowed=review_allowed, retain=retain)
