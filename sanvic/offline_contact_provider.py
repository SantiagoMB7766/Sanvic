"""Conditional plane extrema for one independently supported contact mask.

This offline component consumes predictions only. It never certifies that a
silhouette is a footprint, that support is present, or that identity persists.
"""

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

import cv2
import numpy as np

from .offline_physical_pipeline import PlaneEvidence
from .offline_plane_projection import PlaneProjection, Rect, _outward
from .temporal import MAX_NS, NS_PER_SECOND, ObservationRef


@dataclass(frozen=True, slots=True)
class ContactPrediction:
    """Nonzero pixel centres in the calibration coordinate system.

    footprint_verified requires a connected physical support set and an
    independently justified *two-way* L-infinity error in image pixels.
    continuous also requires an unambiguous single object, no occlusion
    and a stationary camera. Missing claims default to abstention.
    """

    mask: np.ndarray
    support_verified: bool = False
    footprint_verified: bool = False
    continuous: bool = False

    def __post_init__(self) -> None:
        if any(type(x) is not bool for x in (
            self.support_verified, self.footprint_verified, self.continuous,
        )):
            raise ValueError('Expected explicit evidence flags')


def _clip_box(hull: list, coeff: tuple[int, ...], limit: Fraction, sign: int) -> Rect:
    """Bounding rectangle of sign*(N-limit*Q)<=0 on a convex hull.

    Q is positive. Intersections use integer signs, rational coordinates
    and directed final rounding. No floating-point slope or epsilon.
    """
    a, b, c = (sign*(coeff[i]*limit.denominator - coeff[i+3]*limit.numerator)
               for i in range(3))
    x0, y0 = hull[-1]
    h0 = a*x0 + b*y0 + c
    xs, ys = [], []
    for x, y in hull:
        h = a*x + b*y + c
        if h <= 0:
            xs.append(x)
            ys.append(y)
        if (h0 < 0 < h) or (h < 0 < h0):
            xs.append(Fraction(x0*h-x*h0, h-h0))
            ys.append(Fraction(y0*h-y*h0, h-h0))
        x0, y0, h0 = x, y, h
    # The witness itself belongs to the clipped hull.
    return (_outward(min(xs), lower=True), _outward(min(ys), lower=True),
            _outward(max(xs), lower=False), _outward(max(ys), lower=False))


def _regions(mask: np.ndarray, projection: PlaneProjection, radius: int):
    x, y, w, h = cv2.boundingRect(mask)
    right, bottom = x+w-1, y+h-1
    height, width = mask.shape
    if (not w or x-radius <= 0 or y-radius <= 0
            or right+radius >= width-1 or bottom+radius >= height-1):
        return None
    u, v, s, t = projection.domain
    if x-radius < u or y-radius < v or right+radius > s or bottom+radius > t:
        return None
    roi = mask[y:y+h, x:x+w]
    # External contours alone miss disconnected islands inside holes.
    if cv2.connectedComponents(roi, connectivity=8)[0] > 2:
        return None
    contours, _ = cv2.findContours(roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE,
                                   offset=(x, y))
    if len(contours) != 1:
        return None
    vertices = cv2.convexHull(contours[0]).reshape(-1, 2)
    a, b, c, d, e, f = projection._coeff

    def nominal(point):
        i, j = point
        return Fraction(a*i+b*j+c, d*i+e*j+f)

    points = vertices.tolist()
    values = [(nominal(p), p) for p in points]
    # Each witness is an actual mask sample, not a corner of its bounding box.
    def witness(point):
        i, j = point
        return projection.project_interval((i-radius, j-radius, i+radius, j+radius))

    lo, hi = witness(min(values)[1]), witness(max(values)[1])
    if lo is None or hi is None:
        return None
    if radius:
        offsets = np.array([[-radius, -radius], [-radius, radius],
                            [radius, -radius], [radius, radius]], dtype=np.int32)
        expanded = (vertices[:, None, :] + offsets).reshape(-1, 2)
        points = cv2.convexHull(expanded).reshape(-1, 2).tolist()
    # The witness interval already includes calibration error. A *different*
    # extremal location may have error of the opposite sign.
    lower = _clip_box(points, projection._coeff, Fraction(lo[1])+projection._error, 1)
    upper = _clip_box(points, projection._coeff, Fraction(hi[0])-projection._error, -1)
    return lower, upper, (x, y, right, bottom)


class ContactProvider:
    """One bounded run, same projection and timestamps as its offline caller.

    The motion test only vetoes impossible motion. It cannot confer identity.
    Speeds bound motion of each of the four image-axis support extrema.
    """

    def __init__(
        self, session_id: str, projection: PlaneProjection,
        predict: Callable[[ObservationRef, np.ndarray], ContactPrediction | None],
        *, radius_px: int, max_speed_px_s: int, max_gap_ns: int,
    ) -> None:
        ObservationRef(session_id, 0, 0)
        if (type(projection) is not PlaneProjection or not callable(predict)
                or type(radius_px) is not int or not 0 <= radius_px <= 32
                or type(max_speed_px_s) is not int or not 0 <= max_speed_px_s <= MAX_NS
                or type(max_gap_ns) is not int or not 1 <= max_gap_ns <= MAX_NS):
            raise ValueError('Invalid contact profile')
        self._session, self._projection, self._predict = session_id, projection, predict
        self._radius, self._speed, self._gap = radius_px, max_speed_px_s, max_gap_ns
        self._previous: ObservationRef | None = None
        self._shape: tuple[int, ...] | None = None
        self._reachable: list[tuple[int, int]] = []
        self._blocked = False

    def __call__(self, ref: ObservationRef, frame: np.ndarray) -> PlaneEvidence | None:
        if self._blocked:
            return None
        # A failed callback, missing observation or impossible track cannot be
        # repaired by selecting a new object later in this session.
        self._blocked = True
        previous = self._previous
        if (type(ref) is not ObservationRef or ref.session_id != self._session
                or ref.frame_index >= 256 or type(frame) is not np.ndarray
                or frame.ndim != 3 or frame.shape[2] != 3 or frame.dtype != np.uint8
                or min(frame.shape[:2]) < 3 or max(frame.shape[:2]) > 4096
                or frame.nbytes > 2_764_800 or frame.flags.writeable):
            raise ValueError('Invalid borrowed frame or observation')
        if previous is None:
            if ref.frame_index or ref.timestamp_ns:
                return None
            self._shape = frame.shape
            dt = 0
        else:
            dt = ref.timestamp_ns-previous.timestamp_ns
            if (ref.frame_index != previous.frame_index+1 or not 0 < dt <= self._gap
                    or frame.shape != self._shape):
                return None
        prediction = self._predict(ref, frame)
        if prediction is None:
            return None
        if type(prediction) is not ContactPrediction:
            raise ValueError('Expected contact prediction')
        if not (prediction.support_verified and prediction.footprint_verified
                and prediction.continuous):
            return None
        mask = prediction.mask
        if type(mask) is not np.ndarray or mask.dtype != np.uint8 or mask.shape != frame.shape[:2]:
            raise ValueError('Invalid contact mask')
        regions = _regions(mask, self._projection, self._radius)
        if regions is None:
            return None
        lower, upper, bounds = regions
        # Fixed units of 10^-9 pixel prevent cumulative integer-pixel rounding.
        reachable = []
        step = self._speed*dt
        for i, value in enumerate(bounds):
            left = (value-self._radius)*NS_PER_SECOND
            right = (value+self._radius)*NS_PER_SECOND
            if previous is not None:
                low, high = self._reachable[i]
                left, right = max(left, low-step), min(right, high+step)
                if left > right:
                    return None
            reachable.append((left, right))
        self._reachable, self._previous = reachable, ref
        self._blocked = False
        return PlaneEvidence(lower, upper, prediction.support_verified,
                             prediction.footprint_verified, prediction.continuous)
