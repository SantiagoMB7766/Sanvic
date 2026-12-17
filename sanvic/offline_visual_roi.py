"""Nominal ROI ray envelopes for visual experiments, not calibrated footprints."""

from math import isfinite

import numpy as np

from .offline_camera_inclination import top_transfer_model


class VisualRoiProjection:
    """Precompute camera families and grid scaling once per fixed scene.

    Supplied H, height and tilt intervals are hypotheses, not certified
    physical tolerances. The label ROI is not a silhouette or footprint.
    """

    def __init__(self, homographies: tuple[np.ndarray, ...], *, native_size: tuple[int, int],
                 grid_size: tuple[int, int], point_height_mm: float,
                 camera_height_mm: tuple[float, float], body_degrees: tuple[float, float]) -> None:
        for size in (native_size, grid_size):
            if (type(size) is not tuple or len(size) != 2
                    or any(type(v) is not int or not 2 <= v <= 8192 for v in size)):
                raise ValueError('Invalid projection grid')
        if max(grid_size) > 4096 or grid_size[0] * grid_size[1] > 921600:
            raise ValueError('Unbounded projection grid')
        if (type(homographies) is not tuple or not 1 <= len(homographies) <= 4
                or type(point_height_mm) not in (int, float) or not 0 <= point_height_mm <= 10000):
            raise ValueError('Invalid ROI projection profile')
        for bounds in (camera_height_mm, body_degrees):
            if (type(bounds) is not tuple or len(bounds) != 2
                    or any(type(v) not in (int, float) or not isfinite(v) for v in bounds)
                    or not 0 < bounds[0] <= bounds[1]):
                raise ValueError('Invalid camera scenario')
        if camera_height_mm[1] > 100000 or body_degrees[1] >= 90:
            raise ValueError('Invalid camera scenario')
        self._grid = grid_size
        self._scale = np.array(native_size, dtype=np.float64) / grid_size
        self._point_height = point_height_mm
        entries = []
        for h in homographies:
            H = np.array(h, dtype=np.float64, copy=True)
            model = top_transfer_model(H)
            low = max(camera_height_mm[0], model.inclination.height_for_body_degrees(body_degrees[0]))
            high = min(camera_height_mm[1], model.inclination.height_for_body_degrees(body_degrees[1]))
            if not point_height_mm < low <= high < model.inclination.height_per_sine_mm:
                raise ValueError('Empty or invalid camera family')
            H.setflags(write=False)
            entries.append((H, model, low, high))
        self._entries = tuple(entries)

    @property
    def grid_size(self) -> tuple[int, int]:
        return self._grid

    def interval(self, center: tuple[float, float],
                 corners: tuple[tuple[float, float], ...]) -> tuple[float, float] | None:
        """Conditional transverse extent of center and four ROI vertices."""
        if (type(center) is not tuple or type(corners) is not tuple or len(corners) != 4
                or any(type(p) is not tuple or len(p) != 2 or any(
                    type(v) not in (int, float) or not isfinite(v) for v in p
                ) for p in (center, *corners))):
            raise ValueError('Invalid ROI vertices')
        coords = np.array((center, *corners), dtype=np.float64)
        if np.any(coords < 0) or np.any(coords > np.array(self._grid) - 1):
            return None
        p = (coords + .5) * self._scale - .5
        homogeneous = np.column_stack((p, np.ones(5)))
        lo, hi = float('inf'), -float('inf')
        for H, model, low, high in self._entries:
            q = homogeneous @ H.T
            if not np.isfinite(q).all() or np.any(q[:, 2] <= 0):
                return None
            q = q[:, :2] / q[:, 2, None]
            for point in q:
                # At fixed camera height, horizontal position is affine in
                # point height: only z=0 and the declared upper z matter.
                x = float(point[0])
                a, b = model.height_envelope(tuple(point), self._point_height, low, high)
                lo, hi = min(lo, x, a[0]), max(hi, x, b[0])
        if not -1e9 <= lo <= hi <= 1e9:
            return None
        return float(lo), float(hi)
