"""Offline two-frame optical-flow diagnostics for an inanimate-object anchor."""

from dataclasses import dataclass
from math import hypot, isfinite

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class FlowStep:
    center: tuple[float, float] | None
    reason: str
    forward_center: tuple[float, float] | None = None
    cycle_error_px: float | None = None
    min_eigenvalue: float | None = None


def _point(value: np.ndarray | None, status: np.ndarray | None) -> tuple[float, float] | None:
    if value is None or status is None or status.size != 1 or not bool(status.item()):
        return None
    if value.size != 2 or not np.isfinite(value).all():
        return None
    x, y = value.reshape(2)
    return float(x), float(y)


def flow_step(previous: np.ndarray, current: np.ndarray, center: tuple[float, float], *,
              max_displacement_px: float, max_cycle_error_px: float,
              min_eigenvalue: float, crop_radius: int | None = None,
              check_backward: bool = True) -> FlowStep:
    """Measure local LK motion and optional return error in pixel coordinates.

    Caller must provide consecutive, equally sized grayscale frames of a
    verified object scene. A low cycle error is NOT physical continuity, a
    calibrated position interval, or a reliable occlusion detector. An absent
    center must terminate a sequence; never reseed implicitly from this result.
    Cropping is experimental: pyramid borders can alter results.
    """
    if (any(type(f) is not np.ndarray or f.dtype != np.uint8 or f.ndim != 2
            or min(f.shape) < 23 for f in (previous, current))
            or previous.shape != current.shape or type(center) is not tuple or len(center) != 2
            or any(type(v) not in (int, float) or not isfinite(v) for v in center)
            or type(max_displacement_px) not in (int, float) or not 0 < max_displacement_px <= 32
            or type(max_cycle_error_px) not in (int, float) or not 0 < max_cycle_error_px <= 32
            or type(min_eigenvalue) not in (int, float) or not 0 < min_eigenvalue <= 1
            or (crop_radius is not None and (type(crop_radius) is not int or not 32 <= crop_radius <= 128
                 or crop_radius < max_displacement_px + 11))
            or type(check_backward) is not bool):
        raise ValueError("Invalid optical flow inputs")
    h, w = previous.shape
    x, y = center
    if not (11 <= x < w-11 and 11 <= y < h-11):
        return FlowStep(None, "initial_border")
    x0 = y0 = 0
    if crop_radius is not None:
        x0, y0 = max(0, int(x)-crop_radius), max(0, int(y)-crop_radius)
        x1, y1 = min(w, int(x)+crop_radius+1), min(h, int(y)+crop_radius+1)
        previous, current = previous[y0:y1, x0:x1], current[y0:y1, x0:x1]
    local = np.array([[[x-x0, y-y0]]], dtype=np.float32)
    params = dict(winSize=(21, 21), maxLevel=2, criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 30, .01),
                  flags=cv2.OPTFLOW_LK_GET_MIN_EIGENVALS, minEigThreshold=min_eigenvalue)
    moved, status, eig = cv2.calcOpticalFlowPyrLK(previous, current, local, None, **params)
    p = _point(moved, status)
    if p is None or eig is None or eig.size != 1 or not isfinite(float(eig.item())):
        return FlowStep(None, "forward_unavailable")
    eigen = float(eig.item())
    if eigen < min_eigenvalue:
        return FlowStep(None, "weak_texture", min_eigenvalue=eigen)
    forward = (p[0]+x0, p[1]+y0)
    ch, cw = current.shape
    if not (11 <= p[0] < cw-11 and 11 <= p[1] < ch-11):
        return FlowStep(None, "forward_border", forward, min_eigenvalue=eigen)
    if hypot(forward[0]-x, forward[1]-y) > max_displacement_px:
        return FlowStep(None, "excess_displacement", forward, min_eigenvalue=eigen)
    if not check_backward:
        return FlowStep(forward, "forward_only", forward, min_eigenvalue=eigen)
    returned, status, _ = cv2.calcOpticalFlowPyrLK(current, previous, moved, None, **params)
    back = _point(returned, status)
    if back is None:
        return FlowStep(None, "backward_unavailable", forward, min_eigenvalue=eigen)
    error = hypot(back[0]-(x-x0), back[1]-(y-y0))
    if error > max_cycle_error_px:
        return FlowStep(None, "cycle_mismatch", forward, error, eigen)
    return FlowStep(forward, "cycle_candidate", forward, error, eigen)
