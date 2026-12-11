"""Bounded image-plane geometry for a single color-marked lab object.

This is not a detector/classifier, physical occupancy sensor, association
or event producer. A matching component is only an image hypothesis.
"""

from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class ColorGeometry:
    bounds: tuple[float, float] | None
    reason: str
    area_px: int | None = None


def project_color(
    frame: np.ndarray, *, hue: tuple[int, int], saturation_min: int,
    value_min: int, min_area: int, max_area: int, boundary_x: int,
    scale_px: float, padding_px: int,
) -> ColorGeometry:
    """Project a unique HSV component onto a fixed horizontal image normal.

    Pixel extents are half-open; padding expands both ends before projection.
    Small components below min_area are ignored, not certified absent. No
    morphology, reseeding, interpolation, contact or continuity inference.
    Call with a frozen profile on a controlled, stationary-camera scene.
    """
    if (type(frame) is not np.ndarray or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3
            or min(frame.shape[:2]) < 3 or frame.nbytes > 2_764_800):
        raise ValueError("Invalid bounded BGR frame")
    height, width = frame.shape[:2]
    if (type(hue) is not tuple or len(hue) != 2
            or any(type(v) is not int for v in hue)
            or not 0 <= hue[0] <= hue[1] <= 179
            or any(type(v) is not int or not 0 <= v <= 255
                   for v in (saturation_min, value_min))
            or saturation_min == 0 or value_min == 0
            or type(min_area) is not int or type(max_area) is not int
            or not 1 <= min_area <= max_area <= height * width
            or type(boundary_x) is not int or not 0 < boundary_x < width
            or type(scale_px) not in (int, float)
            or not max(boundary_x, width-boundary_x) <= scale_px <= 2 * width
            or not isfinite(scale_px)
            or type(padding_px) is not int or not 0 <= padding_px <= 32):
        raise ValueError("Invalid color geometry profile")
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (hue[0], saturation_min, value_min),
                       (hue[1], 255, 255))
    del hsv
    # Crop only the bounding rectangle of ALL foreground pixels. Removing
    # exterior zero rows/columns preserves every 8-connected component.
    ox, oy, rw, rh = cv2.boundingRect(mask)
    if rw == 0 or rh == 0:
        return ColorGeometry(None, "no_component")
    _, labels, stats, centers = cv2.connectedComponentsWithStats(
        mask[oy:oy+rh, ox:ox+rw], connectivity=8)
    del labels, centers, mask
    eligible = np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= min_area) + 1
    if eligible.size == 0:
        return ColorGeometry(None, "no_component")
    if eligible.size != 1:
        return ColorGeometry(None, "ambiguous_components")
    x, y, w, h, area = (int(v) for v in stats[int(eligible[0])])
    x += ox
    y += oy
    if area > max_area:
        return ColorGeometry(None, "area_limit", area)
    if (x-padding_px <= 0 or y-padding_px <= 0
            or x+w+padding_px >= width or y+h+padding_px >= height):
        return ColorGeometry(None, "border", area)
    lo = (x-padding_px-boundary_x) / scale_px
    hi = (x+w+padding_px-boundary_x) / scale_px
    return ColorGeometry((lo, hi), "image_hypothesis", area)
