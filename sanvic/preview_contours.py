"""Bounded, visual-only box-guided foreground approximation (not model masks)."""

import math

import cv2
import numpy as np


MAX_CONTOURS = 4
MAX_SIDE = 96
FAST_MAX_SIDE = 64
FAST_MAX_CONTOURS = 2


def approximate_contour(
    frame: np.ndarray, box: tuple[float, float, float, float], *, max_side: int = MAX_SIDE,
) -> np.ndarray | None:
    """One GrabCut iteration on a small ROI; abstain on ambiguous geometry.

    Call only on fresh detections and unmodified BGR pixels. No retained images,
    identities, model outputs or confidence changes. A returned polygon is an
    approximate visual aid, not a validated object mask.
    """
    if type(max_side) is not int or max_side not in (FAST_MAX_SIDE, MAX_SIDE):
        raise ValueError("Unsupported visual contour resolution")
    h, w = frame.shape[:2]
    x1, y1 = math.floor(box[0]), math.floor(box[1])
    x2, y2 = math.ceil(box[2]), math.ceil(box[3])
    if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h):
        return None
    if min(x2 - x1, y2 - y1) < 8:
        return None
    pad = max(2, round(min(x2 - x1, y2 - y1) / 8))
    left, top = max(0, x1 - pad), max(0, y1 - pad)
    right, bottom = min(w, x2 + pad), min(h, y2 + pad)
    rw, rh = right - left, bottom - top
    scale = min(1., max_side / max(rw, rh))
    sw, sh = max(1, round(rw * scale)), max(1, round(rh * scale))
    ax, ay = round((x1 - left) * sw / rw), round((y1 - top) * sh / rh)
    bx, by = round((x2 - left) * sw / rw), round((y2 - top) * sh / rh)
    # Require known background on every side. A clipped or narrow box is not
    # enough information for this heuristic; retain the detector rectangle.
    if not (1 <= ax < bx < sw and 1 <= ay < by < sh and min(bx - ax, by - ay) >= 6):
        return None
    roi = frame[top:bottom, left:right]
    try:
        small = (roi if (sw, sh) == (rw, rh) else
                 cv2.resize(roi, (sw, sh), interpolation=cv2.INTER_LINEAR))
        mask = np.zeros((sh, sw), dtype=np.uint8)
        bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(small, mask, (ax, ay, bx - ax, by - ay), bg, fg, 1, cv2.GC_INIT_WITH_RECT)
        binary = mask & 1
        support = cv2.countNonZero(binary) / ((bx - ax) * (by - ay))
        if not 0.08 <= support <= 0.90:
            return None
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        areas = [cv2.contourArea(c) for c in contours]
        largest = max(range(len(areas)), key=areas.__getitem__)
        if areas[largest] < 12 or areas[largest] < 0.85 * sum(areas):
            return None
        polygon = cv2.approxPolyDP(contours[largest], 1., True)
    except cv2.error:
        return None
    if not 3 <= len(polygon) <= 256:
        return None
    points = polygon.astype(np.float64)
    points[..., 0] = np.clip(np.rint((points[..., 0] + .5) * rw / sw - .5 + left), x1, x2 - 1)
    points[..., 1] = np.clip(np.rint((points[..., 1] + .5) * rh / sh - .5 + top), y1, y2 - 1)
    result = points.astype(np.int32)
    if cv2.contourArea(result) <= 0:
        return None
    return result
