"""Conditional metric bands for a single reference in a fixed boundary frame."""

from math import ceil, floor

from .offline_motion_envelope import _MAX_UM
from .offline_plane_projection import Rect, _corners, _rect
from .offline_projection_bound import _numbers

Band = tuple[int, int]


def metric_bands(
    pixel: Rect, *, domain: Rect, homography: tuple[float, ...],
    errors: tuple[float, ...], camera_foot_um: Rect,
    camera_height_um: tuple[float, float], reference_height_um: tuple[float, float],
) -> tuple[Band, Band]:
    """Return normal and tangent MotionSample bounds, rounded outwards in µm.

    Row-major pixel-to-ground H (normal numerator, tangent numerator,
    shared positive denominator) and absolute coefficient errors must use
    the same scale. Pixel and domain are closed undistorted xyxy boxes.
    Camera foot is a signed (n_min, t_min, n_max, t_max) box in the same
    fixed metric frame. Heights are above that plane. Caller must establish
    all bounds externally, including residual distortion and boundary pose.
    The returned box loses correlations and says nothing about identity.
    """
    rect = _rect(pixel)
    x0, y0, x1, y1 = _rect(domain)
    if not (x0 <= rect[0] <= rect[2] <= x1 and y0 <= rect[1] <= rect[3] <= y1):
        raise ValueError("Pixel outside calibrated domain")
    h = _numbers(homography, 9)
    e = _numbers(errors, 9)
    foot = _numbers(camera_foot_um, 4)
    low, high = _numbers(camera_height_um, 2)
    bottom, top = _numbers(reference_height_um, 2)
    if (min(e) < 0 or foot[0] > foot[2] or foot[1] > foot[3]
            or not 0 <= bottom <= top < low <= high):
        raise ValueError("Invalid calibration or height interval")

    # Nonnegative pixels make each row's coefficient extrema simultaneous.
    # At fixed coefficients a positive-denominator linear fraction attains
    # its extrema at corners. Keep numerator and divisor at the SAME pixel.
    ground = ([], [])
    for x, y in dict.fromkeys(_corners(rect)):
        def row(i):
            value = h[i]*x + h[i+1]*y + h[i+2]
            delta = e[i]*x + e[i+1]*y + e[i+2]
            return value-delta, value+delta

        d_min, d_max = row(6)
        if d_min <= 0:
            raise ValueError("Possible nonpositive projection denominator")
        for axis, values in enumerate(ground):
            a, b = row(3*axis)
            values.extend((a / (d_min if a < 0 else d_max),
                           b / (d_max if b < 0 else d_min)))

    # At height z the ray intersects (1-z/H)*ground + (z/H)*camera_foot.
    ratios = bottom/high, top/low

    def axis_band(i: int) -> Band:
        a, b = min(ground[i]), max(ground[i])
        lower = floor(min(a + r*(foot[i]-a) for r in ratios))
        upper = ceil(max(b + r*(foot[i+2]-b) for r in ratios))
        if lower < -_MAX_UM or upper > _MAX_UM:
            raise ValueError("Outside motion envelope range")
        return lower, upper

    return axis_band(0), axis_band(1)
