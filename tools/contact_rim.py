"""One-pass DEV rim localization on the verified mobile grid. No pixel retention."""
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil, cos, floor, hypot, sin

import cv2
import numpy as np

from sanvic.offline_base_rim import locate_base_rim
from sanvic.temporal import ObservationRef, SessionClock
from tools.contact_gap import Bounds, Reading, Vertical, projective_contact_observer
from tools.contact_review import ContactReview
from tools.contact_transition_lab import Profile
from tools.visual_crossing_execute import ArchiveProfile


@dataclass(frozen=True, slots=True)
class RimView:
    """Trusted per-position calibration, never inferred from the fitted ellipse."""
    pts: int
    segment: int
    roi: tuple[int, int, int, int]
    vertical: Vertical
    error_mpx: int
    hidden_um: int | None
    supported: bool | None
    geometry_verified: bool
    continuity_verified: bool

    def __post_init__(self):
        if (type(self.roi) is not tuple or len(self.roi) != 4
                or any(type(x) is not int or x < 0 for x in self.roi)
                or not all(8 <= b-a <= 256 for a, b in zip(self.roi[:2], self.roi[2:]))
                or type(self.pts) is not int or self.pts < 0
                or type(self.segment) is not int or self.segment < 1
                or type(self.error_mpx) is not int or not 1 <= self.error_mpx <= 32000
                or type(self.vertical) is not Vertical
                or type(self.geometry_verified) is not bool or type(self.continuity_verified) is not bool
                or (self.supported is not None and type(self.supported) is not bool)
                or (self.hidden_um is not None and (type(self.hidden_um) is not int
                                                    or not 0 <= self.hidden_um < 2**53))):
            raise ValueError("Invalid rim measurement settings")


@dataclass(frozen=True, slots=True)
class RimPlan:
    archive: ArchiveProfile
    attempt: str
    views: tuple[RimView | None, ...]
    clock: SessionClock
    profile: Profile
    reviewer: str
    evaluate_allowed: Callable[[], bool]
    review_allowed: Callable[[], bool]
    retain: Callable[[ContactReview], None]


def rim_ordinate(frame: np.ndarray, view: RimView) -> Bounds | None:
    """Estimate the lowermost image ordinate, not a physical contact point."""
    if (type(view) is not RimView or type(frame) is not np.ndarray or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3
            or view.roi[2] > frame.shape[1] or view.roi[3] > frame.shape[0]):
        raise ValueError("Invalid rim input")
    x, y, right, bottom = view.roi
    gray = cv2.cvtColor(frame[y:bottom, x:right], cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    fit = locate_base_rim(gray, (0, 0, w, h)).selected
    if fit is None or fit.angular_bins != 16:
        return None
    # The tangent point of a rotated ellipse can be offset from its centre.
    a, b = fit.axes
    c, s = cos(fit.angle_rad), sin(fit.angle_rad)
    ry = hypot(a*s, b*c)
    px = fit.center[0] + (a*a-b*b)*s*c/ry
    py = fit.center[1] + ry
    # Require nearby observed edge support, not just extrapolated geometry.
    edges = cv2.Canny(gray, 60, 120, L2gradient=True)
    u, v = round(px), round(py)
    if not edges[max(0, v-1):v+2, max(0, u-1):u+2].any():
        return None
    pad = view.error_mpx
    low, high = floor((y+py)*1000)-pad, ceil((y+py)*1000)+pad
    if low <= y*1000 or high >= (bottom-1)*1000:
        return None
    return low, high


def bind_rim(plan: RimPlan, archive: ArchiveProfile, attempt: str, permitted: Callable[[], bool]):
    """Create private frame and post-commit callbacks for one run_local_archive call."""
    def live():
        return permitted() is True and plan.evaluate_allowed() is True and permitted() is True

    if type(plan) is not RimPlan or plan.archive is not archive or plan.attempt != attempt:
        raise ValueError("Rim plan does not match capture")
    if not live():
        raise PermissionError("Rim measurement unavailable")
    if (archive.mobile is not True or archive.projection.grid_size != archive.coded_size
            or type(plan.views) is not tuple or len(plan.views) != len(archive.native_pts)
            or type(plan.clock) is not SessionClock or plan.clock.session_id != archive.clip
            or type(plan.profile) is not Profile or type(plan.reviewer) is not str or not plan.reviewer
            or not callable(plan.review_allowed) or not callable(plan.retain)):
        raise ValueError("Expected complete native mobile rim plan")
    archive.clock_hz()
    width, height = archive.coded_size
    for view, tick in zip(plan.views, archive.native_pts, strict=True):
        if view is not None and (type(view) is not RimView or view.pts != tick
                                 or view.roi[2] > width or view.roi[3] > height
                                 or view.vertical.marker[0] < 0
                                 or view.vertical.table[1] > (height-1)*1000):
            raise ValueError("Rim plan outside native schedule")
    rows = []

    def observe(ref, frame, detections, baseline, hybrid):
        if not live():
            raise PermissionError("Rim measurement withdrawn")
        i = len(rows)
        if i >= len(plan.views) or ref != ObservationRef(archive.clip, archive.expected_ns[i], i):
            raise ValueError("Rim frame mismatch")
        view = plan.views[i]
        reading = None
        if view is not None and hybrid.segment is not None:
            if hybrid.segment != view.segment:
                raise ValueError("Rim segment mismatch")
            bounds = rim_ordinate(frame, view)
            if bounds is not None:
                reading = Reading(ref, view.pts, view.segment, view.vertical, bounds, view.hidden_um,
                                  view.supported, view.geometry_verified, view.continuity_verified)
        if not live():
            raise PermissionError("Rim measurement withdrawn")
        rows.append(reading)

    def committed(actual, witness, tracks, closed, allowed):
        if not live() or allowed() is not True:
            raise PermissionError("Rim measurement withdrawn")
        observer = projective_contact_observer(
            archive, plan.clock, plan.profile, attempt=attempt, source_sha256=archive.sha256,
            readings=tuple(rows), evaluate_allowed=live, reviewer=plan.reviewer,
            review_allowed=plan.review_allowed, retain=plan.retain)
        observer(actual, witness, tracks, closed, allowed)

    return observe, committed
