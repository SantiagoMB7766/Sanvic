"""Conditional camera inclination from an ideal central planar homography."""

from dataclasses import dataclass
from math import asin, degrees, isfinite, radians, sin, sqrt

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

    def height_for_body_degrees(self, angle_deg: float) -> float:
        """Conditional inverse of body_degrees, not an external height measure."""
        if not isfinite(angle_deg) or not 0 < angle_deg < 90:
            raise ValueError('Angle incompatible with downward pose')
        return self.height_per_sine_mm * sin(radians(angle_deg))

    def height_sensitivity(self, low_mm: float, high_mm: float) -> tuple[float, float]:
        """Monotonic endpoints for a fixed H; no bound on model error."""
        if low_mm > high_mm:
            raise ValueError('Reversed height range')
        return self.body_degrees(low_mm), self.body_degrees(high_mm)


def _plane_geometry(image_to_floor: np.ndarray):
    """Shared ideal central camera decomposition; no physical flags."""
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
    return InclinationModel(scale), G, g, u, U


def inclination_model(image_to_floor: np.ndarray) -> InclinationModel:
    """Build once per H; subsequent height queries are scalar operations.

    H maps image pixels to a right-handed floor system in mm (z into floor).
    Assumes central projection, square pixels, zero skew and downward axis.
    Image/body angle equivalence also requires a normal optical axis.
    Reject affine, singular and incompatible handedness; no physical flags.
    """
    return _plane_geometry(image_to_floor)[0]


@dataclass(frozen=True, slots=True)
class TopTransferModel:
    """Ideal camera family C(h)=constant+sine*sqrt(1-(h/S)^2).

    A rectified ray intersection Q and a known vertical point height z
    give horizontal position Q+z/h*(C(h)-Q). The supplied ray must be the
    centre of an observed top and the object upright to interpret this
    as a base centre. No physical bounds, visibility or contact flags.
    """

    inclination: InclinationModel
    center_constant_mm: tuple[float, float]
    center_sine_mm: tuple[float, float]

    def __post_init__(self) -> None:
        if not isinstance(self.inclination, InclinationModel):
            raise ValueError('Invalid inclination model')
        for vector in (self.center_constant_mm, self.center_sine_mm):
            if type(vector) is not tuple or len(vector) != 2 or not all(map(isfinite, vector)):
                raise ValueError('Invalid center coefficients')

    def position(self, q: tuple[float, float], z: float, h: float) -> tuple[float, float]:
        """Evaluate one conditional horizontal position, in mm."""
        S = self.inclination.height_per_sine_mm
        if (len(q) != 2 or not all(map(isfinite, q)) or not isfinite(z)
                or not isfinite(h) or not 0 <= z < h < S):
            raise ValueError('Invalid transfer geometry')
        ratio = h/S
        s = sqrt((1-ratio)*(1+ratio))
        factor = z/h
        xy = tuple(x+factor*(a+b*s-x) for x, a, b in zip(
            q, self.center_constant_mm, self.center_sine_mm, strict=True))
        if not all(map(isfinite, xy)):
            raise ValueError('Nonfinite transfer')
        return xy

    def height_envelope(
        self, q: tuple[float, float], z: float, low: float, high: float,
    ) -> tuple[tuple[float, float], tuple[float, float]]:
        """Component minima/maxima over continuous height, fixed ideal H.

        Endpoints plus at most two interior stationary heights suffice.
        No outward rounding; not a certified interval or joint feasible set.
        """
        if low > high:
            raise ValueError('Reversed height range')
        points = [self.position(q, z, low), self.position(q, z, high)]
        S = self.inclination.height_per_sine_mm
        if z and low < high:
            for x, a, b in zip(q, self.center_constant_mm, self.center_sine_mm, strict=True):
                delta = a-x
                if delta:
                    s = -b/delta
                    if 0 < s < 1:
                        h = S*sqrt((1-s)*(1+s))
                        if low < h < high:
                            points.append(self.position(q, z, h))
        return tuple(min(p[i] for p in points) for i in range(2)), tuple(
            max(p[i] for p in points) for i in range(2))


def top_transfer_model(image_to_floor: np.ndarray) -> TopTransferModel:
    """Build the fixed-H ideal family once; no runtime consumer."""
    inclination, G, g, u, U = _plane_geometry(image_to_floor)
    v = np.array([-u[1], u[0]])
    e = G[:2, :2] @ u / U
    n = np.array([-e[1], e[0]])
    w = (G[:2, 2] - G[:2, :2] @ v / g) / U
    constant = -(e @ w)*u-v/g
    sine = -(n @ w)*v
    return TopTransferModel(inclination, tuple(map(float, constant)), tuple(map(float, sine)))
