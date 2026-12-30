"""Bounded visual anchor tracking for an explicitly seeded offline object.

A visual segment is not physical identity, support or a footprint. In
particular, a label above the plane must never be projected as ground contact.
"""

from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from math import ceil, floor, hypot, isfinite

import cv2
import numpy as np

from .offline_physical_decision import PhysicalObservation
from .offline_similarity import fit_similarity
from .temporal import MAX_NS, ObservationRef


@dataclass(frozen=True, slots=True)
class TrackingProfile:
    min_ncc: float = .72
    min_separation: float = .08
    max_cycle_px: float = 1.
    max_displacement_px: float = 48.
    max_residual_px: float = 1.5
    max_gap_ns: int = 80_000_000

    def __post_init__(self) -> None:
        limits = ((self.min_ncc, 0, 1), (self.min_separation, 0, 1),
                  (self.max_cycle_px, 0, 8), (self.max_displacement_px, 0, 128),
                  (self.max_residual_px, 0, 8))
        if (any(type(v) not in (int, float) or not lo < v <= hi or not isfinite(v)
                for v, lo, hi in limits)
                or type(self.max_gap_ns) is not int or not 1 <= self.max_gap_ns <= MAX_NS):
            raise ValueError('Invalid visual tracking profile')


@dataclass(frozen=True, slots=True)
class VisualTrack:
    ref: ObservationRef
    center: tuple[float, float] | None
    corners: tuple[tuple[float, float], ...] | None
    segment: int | None
    reason: str
    score: float | None = None
    separation: float | None = None
    inliers: int = 0
    residual_px: float | None = None
    break_reason: str | None = None

    def physical_observation(self) -> PhysicalObservation:
        """Keep every row and explicitly abstain from uncorroborated physics."""
        return PhysicalObservation(self.ref, None, False, False, False)


def _gray(frame: np.ndarray) -> None:
    if (type(frame) is not np.ndarray or frame.dtype != np.uint8 or frame.ndim != 2
            or min(frame.shape) < 24 or max(frame.shape) > 4096
            or frame.size > 921_600):
        raise ValueError('Invalid bounded grayscale frame')


def _corners(x: int, y: int, w: int, h: int) -> np.ndarray:
    return np.array(((x, y), (x+w-1, y), (x+w-1, y+h-1), (x, y+h-1)), dtype=float)


def _recovery_maps(gray: np.ndarray, templates: tuple[np.ndarray, ...],
                   pool: ThreadPoolExecutor) -> tuple[np.ndarray, ...]:
    """Three independent maps. Join every reader before returning even on error."""
    if len(templates) != 3:
        raise ValueError('Expected the entire recovery bank')
    jobs = []
    try:
        for template in templates[:2]:
            jobs.append(pool.submit(cv2.matchTemplate, gray, template, cv2.TM_CCOEFF_NORMED))
        last = cv2.matchTemplate(gray, templates[2], cv2.TM_CCOEFF_NORMED)
        return jobs[0].result(), jobs[1].result(), last
    finally:
        wait(jobs)


def _peak(gray: np.ndarray, templates: tuple[np.ndarray, ...],
          pool: ThreadPoolExecutor | None = None, *, local_maps=()):
    # One response map per fixed scale. Compare competitors across the whole bank.
    maps = _recovery_maps(gray, templates, pool) if pool is not None else None
    responses = []
    for i, template in enumerate(templates):
        h, w = template.shape
        response = (cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
                    if maps is None else maps[i])
        responses.append((response, w, h, 0, 0))
    responses.extend(local_maps)
    return _rank_maps(responses)


def _rank_maps(responses):
    """Rank complete and local maps in image coordinates, consuming their scores."""
    candidates = []
    for response, w, h, ox, oy in responses:
        _, score, _, (x, y) = cv2.minMaxLoc(response)
        candidates.append((float(score), x+ox, y+oy, w, h))
    score, x, y, w, h = max(candidates)
    cx, cy = x+w/2, y+h/2
    competitor = -1.
    for (response, tw, th, ox, oy), (upper, px, py, _, _) in zip(responses, candidates):
        # Keep the original local window for larger templates, but never
        # suppress a placement that shares no pixels with the winner.
        # Clip in local coordinates; a refinement ROI may be wholly disjoint.
        left = max(0, floor(cx-tw/2-w)-ox, x-tw+1-ox)
        right = min(response.shape[1], ceil(cx-tw/2+w+1)-ox, x+w-ox)
        top = max(0, floor(cy-th/2-h)-oy, y-th+1-oy)
        bottom = min(response.shape[0], ceil(cy-th/2+h+1)-oy, y+h-oy)
        if left < right and top < bottom:
            response[top:bottom, left:right] = -2
        # All maps are distinct, and the mask only inserts -2. If the
        # previous maximum survives, it is still the maximum (above -1).
        if upper <= competitor:
            continue
        if left <= px-ox < right and top <= py-oy < bottom:
            upper = float(cv2.minMaxLoc(response)[1])
        competitor = max(competitor, upper)
    return _corners(x, y, w, h), score, score-competitor


def _inside(polygon: np.ndarray, box: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = box
    return bool(np.all(polygon >= (x0, y0)) and np.all(polygon < (x1, y1)))


def _rectify(gray: np.ndarray, corners: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    h, w = shape
    target = _corners(0, 0, w, h)
    matrix = cv2.getAffineTransform(corners[:3].astype(np.float32), target[:3].astype(np.float32))
    return cv2.warpAffine(gray, matrix, (w, h), flags=cv2.INTER_LINEAR)


def _outside_peak(response: np.ndarray, width: int, height: int,
                  bounds: tuple[int, int, int, int]) -> float:
    """Best disjoint placement. Consume the map, excluding overlap on both axes."""
    x, y, w, h = bounds
    response[max(0, y-height+1):y+h, max(0, x-width+1):x+w] = -2
    return max(-1., float(cv2.minMaxLoc(response)[1]))


def _seed_veto(gray: np.ndarray, patch: np.ndarray, polygon: np.ndarray,
               templates: tuple[np.ndarray, ...], profile: TrackingProfile) -> str | None:
    """An alternative can veto the observation, never supply its location."""
    score = float(cv2.matchTemplate(patch, templates[1], cv2.TM_CCOEFF_NORMED)[0, 0])
    if not isfinite(score) or score < profile.min_ncc:
        return 'appearance_changed'
    bounds = cv2.boundingRect(polygon.astype(np.float32))
    # Compare one map at a time. The native scale often resolves a veto early.
    for template in (templates[1], templates[0], templates[2]):
        height, width = template.shape
        response = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        competitor = _outside_peak(response, width, height, bounds)
        del response
        if score - competitor < profile.min_separation:
            return 'ambiguous'
    return None


@dataclass(frozen=True, slots=True)
class PartialSupport:
    """Rectified seed region only. Not a track, full box, or physical witness."""
    ref: ObservationRef
    side: str
    corners: tuple[tuple[float, float], ...]
    min_ncc: float
    separation: float


def _half(shape, side):
    h, w = shape
    if side == 'left':
        return 0, 0, w//2, h
    if side == 'right':
        return w//2, 0, w, h
    if side == 'top':
        return 0, 0, w, h//2
    return 0, h//2, w, h


def _partial_region(ref, gray, patch, polygon, templates, profile):
    """Only for continuing flow rejected by global seed appearance."""
    seed = templates[1]
    h, w = seed.shape
    scores = {}
    for iy, rows in enumerate((slice(None, h//2), slice(h//2, None))):
        for ix, cols in enumerate((slice(None, w//2), slice(w//2, None))):
            a, b = patch[rows, cols], seed[rows, cols]
            if min(float(a.std()), float(b.std())) < 2:
                continue
            score = float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0])
            if isfinite(score) and score >= profile.min_ncc:
                scores[2*iy+ix] = score
    # Reject isolated, diagonal and non-unique explanations.
    side = {(0, 1): 'top', (2, 3): 'bottom', (0, 2): 'left', (1, 3): 'right'}.get(tuple(scores))
    if side is None:
        return None
    # Use the same pixel-centre convention as _rectify, including odd sizes.
    x, y, right, bottom = _half(seed.shape, side)
    uv = _corners(x, y, right-x, bottom-y) / (w-1, h-1)
    basis = np.stack((polygon[1]-polygon[0], polygon[3]-polygon[0]))
    points = polygon[0] + uv @ basis
    visible_bounds = cv2.boundingRect(points.astype(np.float32))
    score = min(scores.values())
    bounds = cv2.boundingRect(polygon.astype(np.float32))
    margin = 2.
    for template in (templates[1], templates[0], templates[2]):
        x, y, right, bottom = _half(template.shape, side)
        for region, exclude in ((template[y:bottom, x:right], visible_bounds), (template, bounds)):
            if float(region.std()) < 2:
                return None
            th, tw = region.shape
            peak = _outside_peak(cv2.matchTemplate(gray, region, cv2.TM_CCOEFF_NORMED),
                                 tw, th, exclude)
            margin = min(margin, score - peak)
            if peak >= profile.min_ncc or margin < profile.min_separation:
                return None
    return PartialSupport(ref, side, tuple(tuple(map(float, xy)) for xy in points), score, margin)


class BottleTracker:
    """One session, <=16 points, one prior grayscale frame and fixed seed bank.

    LK proposes a similarity transform from actual consecutive observations;
    forward/backward checks, robust consensus, adjacent-patch NCC and a
    spatial competitor veto reject hypotheses. The appearance patch adapts
    only after acceptance: gradual drift remains possible. Recovery uses the
    immutable initial seed bank and starts a new visual segment. No predicted
    points are returned during loss. No camera-motion or occlusion certificate.
    """

    # The archive pool uses these three maps. Index 1 is the native patch.
    _recovery_scales = (.85, 1., 1.15)

    def __init__(self, session_id: str, seed_box: tuple[int, int, int, int], *,
                 profile: TrackingProfile = TrackingProfile(),
                 recovery_pool: ThreadPoolExecutor | None = None,
                 seed_guard: bool = False, partial_support: bool = False,
                 diagnostic_only: bool = False) -> None:
        ObservationRef(session_id, 0, 0)
        if (type(seed_box) is not tuple or len(seed_box) != 4
                or any(type(v) is not int for v in seed_box)
                or min(seed_box) < 0 or not 12 <= seed_box[2]-seed_box[0] <= 128
                or not 12 <= seed_box[3]-seed_box[1] <= 128
                or type(profile) is not TrackingProfile):
            raise ValueError('Invalid visual seed')
        self._session, self._seed_box, self._profile = session_id, seed_box, profile
        if type(seed_guard) is not bool:
            raise ValueError('Explicit seed guard flag required')
        if type(partial_support) is not bool or (partial_support and not seed_guard):
            raise ValueError('Partial support requires the seed guard')
        if type(diagnostic_only) is not bool or (diagnostic_only and not partial_support):
            raise ValueError('Diagnostic-only mode requires partial support')
        self._diagnostic_only = diagnostic_only
        self._last_veto = None
        self._partial_enabled = partial_support
        self._partial: PartialSupport | None = None
        self._seed_guard = seed_guard
        self._guard_cut = False
        self._guard_offset = 0
        self._recovery_pool = recovery_pool
        self._last: ObservationRef | None = None
        self._shape: tuple[int, int] | None = None
        self._templates: tuple[np.ndarray, ...] = ()
        self._previous = self._points = self._patch = self._polygon = None
        self._segment = 0
        self._closed = False

    @property
    def partial(self) -> PartialSupport | None:
        """Latest frame only. Never used to initialize, update or recover a track."""
        return self._partial

    def close(self) -> None:
        self._partial = None
        self._recovery_pool = None  # The archive owns and joins this borrowed pool.
        self._previous = self._points = self._patch = self._polygon = None
        self._templates = ()
        self._closed = True

    def _lose(self) -> None:
        self._previous = self._points = self._patch = self._polygon = None

    def _features(self, gray: np.ndarray, polygon: np.ndarray):
        # Round before translating: half-pixel ties depend on absolute parity.
        vertices = np.rint(polygon).astype(np.int32)
        x, y, w, h = cv2.boundingRect(vertices)
        top = 0
        if (w and h and 0 <= x and x+w <= gray.shape[1]
                and 0 <= y and y+h <= gray.shape[0]):
            # Three rows cover Sobel, the 3x3 covariance and local maxima.
            # Keep the entire width to preserve the order of tied responses.
            top = max(0, y-3)
            gray = gray[top:min(gray.shape[0], y+h+3)]
            if top:
                vertices[..., 1] -= top
        mask = np.zeros(gray.shape, np.uint8)
        cv2.fillConvexPoly(mask, vertices, 255)
        mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
        points = cv2.goodFeaturesToTrack(gray, 16, .01, 4, mask=mask, blockSize=3)
        if top and points is not None:
            points[:, :, 1] += top
        return points

    def update(
        self, ref: ObservationRef, gray: np.ndarray | None, *,
        support_box: tuple[float, float, float, float] | None = None,
    ) -> VisualTrack:
        """Optionally veto a visual anchor outside a same-frame object box.

        This is an appearance check, not a physical or identity certificate.
        Rejection breaks guarded continuity. The explicit diagnostic-only
        mode retains the unguarded primary result while evaluating the same
        guard and partial region; its side output cannot certify that result.
        """
        if self._closed:
            raise RuntimeError('Visual tracker is closed')
        try:
            # Keep references only to the small previous patch and polygon.
            # Compare the owned frame before _update replaces it.
            same = (self._seed_guard and self._previous is not None
                    and type(gray) is np.ndarray and gray.dtype == np.uint8
                    and np.array_equal(gray, self._previous))
            old_patch, old_polygon = self._patch, self._polygon
            preceding = self._partial
            self._partial = None
            result = self._update(ref, gray, support_box)
            if not self._seed_guard or result.center is None:
                return result
            # The baseline evolves independently. A rejection must not trigger
            # a different future recovery or replace the proposed geometry.
            repeat = (same and result.reason == 'flow' and np.array_equal(old_patch, self._patch)
                      and cv2.boundingRect(old_polygon.astype(np.float32))
                      == cv2.boundingRect(self._polygon.astype(np.float32)))
            veto = self._last_veto if repeat else _seed_veto(
                gray, self._patch, self._polygon, self._templates, self._profile)
            self._last_veto = veto
            if veto is not None:
                if (self._partial_enabled and veto == 'appearance_changed' and result.reason == 'flow'
                        and (not self._guard_cut or preceding is not None)):
                    if repeat and preceding is not None and np.array_equal(old_polygon, self._polygon):
                        partial = replace(preceding, ref=ref)
                    else:
                        partial = _partial_region(ref, gray, self._patch, self._polygon,
                                                  self._templates, self._profile)
                    if partial is not None and (preceding is None or preceding.side == partial.side):
                        self._partial = partial
                self._guard_cut = True
                if self._diagnostic_only:
                    return result
                return VisualTrack(ref, None, None, None, veto, break_reason='seed_veto')
            if self._guard_cut:
                self._guard_cut = False
                if result.reason == 'flow':
                    self._guard_offset += 1
                    if not self._diagnostic_only:
                        return replace(result, segment=result.segment+self._guard_offset,
                                       reason='reacquired', break_reason='seed_veto')
            if self._guard_offset and not self._diagnostic_only:
                return replace(result, segment=result.segment+self._guard_offset)
            return result
        except BaseException:
            self.close()
            raise

    def _update(
        self, ref: ObservationRef, gray: np.ndarray | None,
        support_box: tuple[float, float, float, float] | None,
    ) -> VisualTrack:
        if type(ref) is not ObservationRef or ref.session_id != self._session:
            raise ValueError('Mixed visual session')
        last = self._last
        if ((last is None and (ref.frame_index != 0 or ref.timestamp_ns != 0))
                or (last is not None and (ref.frame_index <= last.frame_index
                                         or ref.timestamp_ns <= last.timestamp_ns))):
            raise ValueError('Invalid visual observation order')
        self._last = ref
        if gray is None:
            self._lose()
            return VisualTrack(ref, None, None, None, 'missing_frame')
        _gray(gray)
        if support_box is not None:
            if (type(support_box) is not tuple or len(support_box) != 4
                    or any(type(v) not in (int, float) or not isfinite(v) for v in support_box)):
                raise ValueError('Invalid visual support box')
            x0, y0, x1, y1 = support_box
            if not (0 <= x0 < x1 <= gray.shape[1] and 0 <= y0 < y1 <= gray.shape[0]):
                raise ValueError('Invalid visual support box')
        if self._shape is not None and gray.shape != self._shape:
            raise ValueError('Visual frame shape changed')
        patch = None
        if not self._templates:
            # A frame was validated but the selected patch failed its vetoes.
            # Keep consuming the timeline without seeding on a later image.
            if self._shape is not None:
                return VisualTrack(ref, None, None, None, 'no_recovery')
            if ref.frame_index != 0:
                raise ValueError('Missing initial seed frame')
            x0, y0, x1, y1 = self._seed_box
            if x1 >= gray.shape[1]-2 or y1 >= gray.shape[0]-2 or min(x0, y0) < 2:
                raise ValueError('Visual seed outside interior')
            polygon = _corners(x0, y0, x1-x0, y1-y0)
            if support_box is not None and not _inside(polygon, support_box):
                return VisualTrack(ref, None, None, None, 'detector_disagreement')
            seed = gray[y0:y1, x0:x1].copy()
            largest = max(self._recovery_scales)
            if (round(seed.shape[1]*largest) > gray.shape[1]
                    or round(seed.shape[0]*largest) > gray.shape[0]):
                raise ValueError('Seed recovery bank exceeds frame')
            if float(seed.std()) < 2:
                raise ValueError('Insufficient seed texture')
            self._shape = gray.shape
            reason, score, separation, inliers, residual = 'seed', 1., None, 0, None
        else:
            gap = last is None or ref.frame_index != last.frame_index+1 or ref.timestamp_ns-last.timestamp_ns > self._profile.max_gap_ns
            if gap:
                self._lose()
            flow = self._flow(gray) if self._previous is not None else (None, 'lost', None, 0, None, None)
            polygon, failure, score, inliers, residual, patch = flow
            if polygon is None:
                self._lose()
                polygon, score, separation = self._recover(gray)
                if score < self._profile.min_ncc or separation < self._profile.min_separation:
                    return VisualTrack(ref, None, None, None, failure if failure != 'lost' else 'no_recovery',
                                       score, separation, inliers, residual,
                                       'gap' if gap else failure)
                reason = 'reacquired'
            else:
                separation = None
                reason = 'flow'
        if support_box is not None and not _inside(polygon, support_box):
            self._lose()
            return VisualTrack(ref, None, None, None, 'detector_disagreement', score)
        # A cropped template from this candidate only vetoes a distinct lookalike.
        # Its self-match does not establish appearance; _flow checked the prior patch.
        x, y, w, h = cv2.boundingRect(polygon.astype(np.float32))
        if (x < 2 or y < 2 or x+w >= gray.shape[1]-2 or y+h >= gray.shape[0]-2
                or w > 256 or h > 256):
            self._lose()
            return VisualTrack(ref, None, None, None, 'border_or_size')
        _, _, unique_delta = _peak(gray, (gray[y:y+h, x:x+w].copy(),))
        if unique_delta < self._profile.min_separation:
            self._lose()
            return VisualTrack(ref, None, None, None, 'ambiguous', score, unique_delta)
        points = self._features(gray, polygon)
        if points is None or len(points) < 6:
            self._lose()
            return VisualTrack(ref, None, None, None, 'weak_features', score, unique_delta)
        if reason == 'seed':
            self._templates = tuple(
                cv2.resize(seed, (round(seed.shape[1]*scale), round(seed.shape[0]*scale)),
                           interpolation=cv2.INTER_LINEAR)
                for scale in self._recovery_scales
            )
        if reason != 'flow':
            self._segment += 1
        self._previous, self._points, self._polygon = gray.copy(), points, polygon
        # Commit the exact rectification checked by NCC only after all vetoes.
        self._patch = patch if patch is not None else _rectify(gray, polygon, self._templates[1].shape)
        center = tuple(float(v) for v in polygon.mean(axis=0))
        return VisualTrack(ref, center, tuple(tuple(float(v) for v in p) for p in polygon),
                           self._segment, reason, score, min(unique_delta, separation) if separation is not None else unique_delta,
                           inliers, residual, 'recovery_break' if reason == 'reacquired' else None)

    def _recover(self, gray: np.ndarray):
        return _peak(gray, self._templates, self._recovery_pool)

    def _flow(self, gray: np.ndarray):
        profile = self._profile
        params = dict(winSize=(21, 21), maxLevel=2,
                      criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 30, .01),
                      minEigThreshold=.0001)
        moved, forward, _ = cv2.calcOpticalFlowPyrLK(self._previous, gray, self._points, None, **params)
        if moved is None or forward is None or not np.isfinite(moved).all():
            return None, 'forward_unavailable', None, 0, None, None
        back, backward, _ = cv2.calcOpticalFlowPyrLK(gray, self._previous, moved, None, **params)
        if back is None or backward is None or not np.isfinite(back).all():
            return None, 'backward_unavailable', None, 0, None, None
        source, target = self._points.reshape(-1, 2), moved.reshape(-1, 2)
        keep = ((forward.ravel() != 0) & (backward.ravel() != 0)
                & (np.linalg.norm(back.reshape(-1, 2)-source, axis=1) <= profile.max_cycle_px)
                & (np.linalg.norm(target-source, axis=1) <= profile.max_displacement_px))
        if int(keep.sum()) < 6:
            return None, 'insufficient_flow', None, int(keep.sum()), None, None
        fit = fit_similarity(source[keep], target[keep], tolerance_px=profile.max_residual_px,
                             min_span_px=4.)
        if fit.matrix is None or len(fit.inliers) < 6:
            return None, 'inconsistent_flow', None, len(fit.inliers), fit.rms_px, None
        matrix = fit.matrix
        if not .8 <= hypot(matrix[0, 0], matrix[1, 0]) <= 1.25:
            return None, 'scale_jump', None, len(fit.inliers), fit.rms_px, None
        polygon = self._polygon @ matrix[:, :2].T + matrix[:, 2]
        if (np.any(polygon < 2) or np.any(polygon[:, 0] >= gray.shape[1]-2)
                or np.any(polygon[:, 1] >= gray.shape[0]-2)):
            return None, 'flow_border', None, len(fit.inliers), fit.rms_px, None
        patch = _rectify(gray, polygon, self._patch.shape)
        score = float(cv2.matchTemplate(patch, self._patch, cv2.TM_CCOEFF_NORMED)[0, 0])
        if not isfinite(score) or score < profile.min_ncc or float(patch.std()) < 2:
            return None, 'appearance_changed', score, len(fit.inliers), fit.rms_px, None
        return polygon, 'flow', score, len(fit.inliers), fit.rms_px, patch
