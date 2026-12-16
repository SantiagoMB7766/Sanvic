"""Local basal-rim hypotheses. Ellipse fits never establish physical contact."""

from dataclasses import dataclass
from math import cos, hypot, isfinite, nextafter, sin

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class RimEllipse:
    center: tuple[float, float]
    axes: tuple[float, float]  # semi-axes, in the order used by angle_rad
    angle_rad: float
    angular_bins: int
    support_points: int
    radial_max_px: float

    def __post_init__(self) -> None:
        if (type(self.center) is not tuple or len(self.center) != 2
                or type(self.axes) is not tuple or len(self.axes) != 2
                or any(type(v) not in (int, float) or not -1e6 <= v <= 1e6
                       for v in (*self.center, *self.axes, self.angle_rad, self.radial_max_px))
                or not 0 < min(self.axes) <= max(self.axes) <= 256
                or not 0 <= self.radial_max_px <= 8
                or type(self.angular_bins) is not int or not 12 <= self.angular_bins <= 16
                or type(self.support_points) is not int or not 20 <= self.support_points <= 512):
            raise ValueError('Invalid rim ellipse')

    def image_envelope(self, padding_px: float = 0.) -> tuple[float, float, float, float]:
        """Ellipse image extrema, widened by caller-supplied padding.

        Padding and numerical rounding do not certify localization error,
        optical distortion, model error or a physical footprint.
        """
        if type(padding_px) not in (int, float) or not 0 <= padding_px <= 32:
            raise ValueError('Invalid rim padding')
        x, y = self.center
        a, b = self.axes
        c, s = cos(self.angle_rad), sin(self.angle_rad)
        rx, ry = hypot(a*c, b*s)+padding_px, hypot(a*s, b*c)+padding_px
        return (nextafter(x-rx, -float('inf')), nextafter(y-ry, -float('inf')),
                nextafter(x+rx, float('inf')), nextafter(y+ry, float('inf')))


@dataclass(frozen=True, slots=True)
class RimResult:
    selected: RimEllipse | None
    candidates: tuple[RimEllipse, ...]
    reason: str
    edge_pixels: int
    components: int


def _parameters(min_axis_px: float, max_axis_px: float, residual_px: float) -> None:
    if (any(type(v) not in (int, float) for v in (min_axis_px, max_axis_px, residual_px))
            or not 2 <= min_axis_px <= max_axis_px <= 256
            or not 0 < residual_px <= 8):
        raise ValueError('Invalid rim fitting profile')


def fit_rim_points(points: np.ndarray, *, min_axis_px: float = 6.,
                   max_axis_px: float = 128., residual_px: float = 1.5) -> RimEllipse | None:
    """Fit <=512 observed image points, trimming at most one quarter.

    A fit requires >=12 of 16 angular sectors, bounded axes/aspect and
    radial displacement. That displacement is a fit diagnostic, not an
    orthogonal-distance estimate or a bound on the unobserved physical rim.
    A short arc must abstain even if an ellipse fits it numerically.
    """
    _parameters(min_axis_px, max_axis_px, residual_px)
    if (type(points) is not np.ndarray or points.ndim != 2 or points.shape[1] != 2
            or not 0 <= len(points) <= 512 or points.dtype.kind not in 'fiu'
            or not np.isfinite(points).all() or np.any(np.abs(points.astype(float)) > 1e6)):
        raise ValueError('Invalid bounded rim points')
    if len(points) < 20:
        return None
    points = np.unique(points.astype(float), axis=0)
    if len(points) < 20:
        return None
    spread = np.linalg.eigvalsh(np.cov(points.T))
    if spread[0] <= 1e-4*spread[1]:
        return None
    kept = np.ones(len(points), bool)
    for _ in range(3):
        if int(kept.sum()) < 20:
            return None
        # OpenCV accepts float32. Centre in float64 first so a large image
        # offset does not consume the precision of small local rim details.
        origin = points[kept].mean(axis=0)
        (x, y), (wa, wb), angle = cv2.fitEllipse((points[kept]-origin).astype(np.float32))
        x, y = x+origin[0], y+origin[1]
        a, b, theta = wa/2, wb/2, np.deg2rad(angle)
        if (not all(isfinite(v) for v in (x, y, a, b, theta))
                or not min_axis_px <= min(a, b) <= max(a, b) <= max_axis_px
                or max(a, b) > 5*min(a, b)):
            return None
        c, s = cos(theta), sin(theta)
        q = (points-(x, y)) @ np.array(((c, -s), (s, c)))
        norm = np.linalg.norm(q, axis=1)
        unit = np.hypot(q[:, 0]/a, q[:, 1]/b)
        if np.any(unit == 0):
            return None
        errors = np.abs(norm-norm/unit)
        admitted = errors <= residual_px
        if int(admitted.sum())*4 < 3*len(points):
            return None
        if np.array_equal(admitted, kept):
            break
        kept = admitted
    else:
        # A nonconverged trimming set has no final fit over exactly its support.
        return None
    angles = np.mod(np.arctan2(q[kept, 1]/b, q[kept, 0]/a), 2*np.pi)
    bins = len(np.unique(np.minimum((angles*16/(2*np.pi)).astype(int), 15)))
    if bins < 12:
        return None
    return RimEllipse((float(x), float(y)), (float(a), float(b)), float(theta),
                      bins, int(kept.sum()), float(errors[kept].max()))


def locate_base_rim(gray: np.ndarray, roi: tuple[int, int, int, int], *,
                    canny: tuple[int, int] = (60, 120), min_axis_px: float = 6.,
                    max_axis_px: float = 128., residual_px: float = 1.5) -> RimResult:
    """Inspect an explicit base ROI of <=256x256, without following a label.

    One connected Canny band is fitted once using its pixels, so the two
    contour interfaces of that same band are not counted as two rims.
    Distinct connected rings remain distinct: no largest-ring heuristic.
    No morphology fills gaps; no camera/plane/support certification.
    """
    _parameters(min_axis_px, max_axis_px, residual_px)
    if (type(gray) is not np.ndarray or gray.dtype != np.uint8 or gray.ndim != 2
            or min(gray.shape) < 8 or max(gray.shape) > 8192
            or type(roi) is not tuple or len(roi) != 4
            or any(type(v) is not int for v in roi)
            or not 0 <= roi[0] < roi[2] <= gray.shape[1]
            or not 0 <= roi[1] < roi[3] <= gray.shape[0]
            or not 8 <= roi[2]-roi[0] <= 256 or not 8 <= roi[3]-roi[1] <= 256
            or type(canny) is not tuple or len(canny) != 2
            or any(type(v) is not int for v in canny)
            or not 1 <= canny[0] < canny[1] <= 255):
        raise ValueError('Invalid local rim image/profile')
    x0, y0, x1, y1 = roi
    edge = cv2.Canny(gray[y0:y1, x0:x1], *canny, L2gradient=True)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(edge, connectivity=8)
    pixels = int(np.count_nonzero(edge))
    eligible = np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= 20)+1
    if len(eligible) > 128:
        return RimResult(None, (), 'component_limit', pixels, count-1)
    candidates = []
    for k in eligible:
        x, y, w, h, area = (int(v) for v in stats[k])
        if x == 0 or y == 0 or x+w == edge.shape[1] or y+h == edge.shape[0]:
            continue
        iy, ix = np.nonzero(labels[y:y+h, x:x+w] == k)
        points = np.column_stack((ix+x+x0, iy+y+y0))
        if len(points) > 512:
            points = points[np.linspace(0, len(points)-1, 512, dtype=int)]
        ellipse = fit_rim_points(points, min_axis_px=min_axis_px,
                                 max_axis_px=max_axis_px, residual_px=residual_px)
        if ellipse is not None:
            bounds = ellipse.image_envelope()
            if bounds[0] <= x0 or bounds[1] <= y0 or bounds[2] >= x1-1 or bounds[3] >= y1-1:
                continue
            candidates.append(ellipse)
            if len(candidates) > 8:
                return RimResult(None, (), 'candidate_limit', pixels, count-1)
    selected = candidates[0] if len(candidates) == 1 else None
    reason = 'image_rim' if selected else 'ambiguous_rims' if candidates else 'insufficient_rim'
    return RimResult(selected, tuple(candidates), reason, pixels, count-1)
