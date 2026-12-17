"""Conditional camera inclination from an ideal central planar homography."""

from dataclasses import dataclass
from math import asin, degrees, isfinite

import numpy as np


@dataclass(frozen=True, slots=True)
class InclinationModel:
    """Height / sin(body tilt), in mm; not a calibration certificate."""

    height_per_sine_mm: float

    def __post_init__(self) -> None:
        if not isfinite(self.height_per_sine_mm) or self.height_per_sine_mm <= 0:
            raise ValueError('Invalid inclination scale')

    def body_degrees(self, height_mm: float) -> float:
        """For a downward axis normal to the body, with known lens height."""
        if not isfinite(height_mm) or not 0 < height_mm < self.height_per_sine_mm:
            raise ValueError('Height incompatible with downward pose')
        return degrees(asin(height_mm / self.height_per_sine_mm))

    def height_sensitivity(self, low_mm: float, high_mm: float) -> tuple[float, float]:
        """Monotonic endpoints for a fixed H; no bound on model error."""
        if low_mm > high_mm:
            raise ValueError('Reversed height range')
        return self.body_degrees(low_mm), self.body_degrees(high_mm)


def inclination_model(image_to_floor: np.ndarray) -> InclinationModel:
    """Build once per H; subsequent height queries are scalar operations.

    H maps image pixels to a right-handed floor system in mm (z into floor).
    Assumes central projection, square pixels, zero skew and downward axis.
    Image/body angle equivalence also requires a normal optical axis.
    Reject affine, singular and incompatible handedness; no physical flags.
    """
    H = np.asarray(image_to_floor, dtype=np.float64)
    if H.shape != (3, 3) or not np.isfinite(H).all():
        raise ValueError('Invalid homography')
    norm = float(np.max(np.abs(H)))
    if norm == 0:
        raise ValueError('Zero homography')
    try:
        G = np.linalg.inv(H / norm)
    except np.linalg.LinAlgError as error:
        raise ValueError('Singular homography') from error
    if not np.isfinite(G).all() or G[2, 2] == 0:
        raise ValueError('Invalid camera origin')
    G /= G[2, 2]
    g = float(np.hypot(*G[2, :2]))
    if not isfinite(g) or g <= 1e-12:
        raise ValueError('Affine or near-affine homography')
    u = np.array([G[2, 1], -G[2, 0]]) / g
    U = float(np.hypot(*(G[:2, :2] @ u)))
    det = float(np.linalg.det(G))
    if not isfinite(U) or U <= 0 or not isfinite(det) or det <= 0:
        raise ValueError('Invalid downward camera geometry')
    # h / sin(beta) = det(G) / (U**2 * g), beta = body tilt.
    scale = ((det / U) / U) / g
    return InclinationModel(scale)
