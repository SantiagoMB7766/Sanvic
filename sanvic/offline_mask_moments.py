"""Offline exact rectangular-run decomposition of binary mask moments."""

import cv2
import numpy as np


class RectangularMask:
    """One contiguous foreground run per row; merge equal adjacent runs."""

    def __init__(self, mask: np.ndarray) -> None:
        if (type(mask) is not np.ndarray or mask.dtype != np.bool_ or mask.ndim != 2
                or not all(1 <= n <= 111 for n in mask.shape)):
            raise ValueError("Expected bounded boolean mask")
        rectangles: list[tuple[int, int, int, int]] = []
        for y, row in enumerate(mask):
            xs = np.flatnonzero(row)
            if not xs.size:
                continue
            x0, x1 = int(xs[0]), int(xs[-1]) + 1
            if x1 - x0 != xs.size:
                raise ValueError("Mask row has multiple runs")
            if rectangles and rectangles[-1][1:] == (y, x0, x1):
                y0 = rectangles[-1][0]
                rectangles[-1] = (y0, y + 1, x0, x1)
            else:
                rectangles.append((y, y + 1, x0, x1))
        if not rectangles:
            raise ValueError("Empty mask")
        self.shape = mask.shape
        self.rectangles = tuple(rectangles)
        self.count = sum((y1-y0)*(x1-x0) for y0, y1, x0, x1 in rectangles)


class IntegralMoments:
    """Reuse two float64 integral tables across all candidate masks."""

    def __init__(self, region: np.ndarray) -> None:
        if (type(region) is not np.ndarray or region.dtype != np.float32 or region.ndim != 2
                or not all(1 <= n <= 175 for n in region.shape)
                or not np.isfinite(region).all() or region.min() < 0 or region.max() > 1):
            raise ValueError("Expected bounded normalized float32 region")
        self._shape = region.shape
        self._sum, self._square = cv2.integral2(region, sdepth=cv2.CV_64F, sqdepth=cv2.CV_64F)

    def moments(self, support: RectangularMask) -> tuple[np.ndarray, np.ndarray]:
        if type(support) is not RectangularMask:
            raise ValueError("Expected rectangular mask support")
        h = self._shape[0] - support.shape[0] + 1
        w = self._shape[1] - support.shape[1] + 1
        if not (1 <= h <= 65 and 1 <= w <= 65):
            raise ValueError("Search surface outside bounds")
        total = np.zeros((h, w), dtype=np.float64)
        square = np.zeros_like(total)
        for y0, y1, x0, x1 in support.rectangles:
            for table, out in ((self._sum, total), (self._square, square)):
                out += table[y1:y1+h, x1:x1+w]
                out -= table[y0:y0+h, x1:x1+w]
                out -= table[y1:y1+h, x0:x0+w]
                out += table[y0:y0+h, x0:x0+w]
        return total, square
