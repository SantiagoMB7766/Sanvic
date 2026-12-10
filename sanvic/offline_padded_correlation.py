"""Experimental bounded CCORR with an unchanged valid search domain."""

import cv2
import numpy as np


def padded_ccorr(region: np.ndarray, template: np.ndarray) -> np.ndarray:
    """Pad the lower/right edges to a 65x65 output, then discard new positions.

    This is mathematically equivalent on the original valid domain, not
    necessarily bit-identical in floating point. No runtime use is implied.
    """
    for value, limit in ((region, 175), (template, 111)):
        if (type(value) is not np.ndarray or value.dtype != np.float32
                or value.ndim != 2 or not all(1 <= n <= limit for n in value.shape)
                or not np.isfinite(value).all() or value.min() < -1 or value.max() > 1):
            raise ValueError("Expected bounded finite float32 values in [-1, 1]")
    h, w = region.shape
    th, tw = template.shape
    oh, ow = h-th+1, w-tw+1
    if not (1 <= oh <= 65 and 1 <= ow <= 65):
        raise ValueError("Search surface outside bounds")
    if (oh, ow) == (65, 65):
        return cv2.matchTemplate(region, template, cv2.TM_CCORR)
    extended = np.zeros((th+64, tw+64), dtype=np.float32)
    extended[:h, :w] = region
    surface = cv2.matchTemplate(extended, template, cv2.TM_CCORR)
    return surface[:oh, :ow].copy()
