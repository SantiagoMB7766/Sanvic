"""Bounded, exact quarter-turn display orientation for offline BGR frames.

No decoder, resizing, crop, timestamp or source admission policy is provided.
The caller supplies the complete FFmpeg DISPLAYMATRIX in native integer order
and records it with the original frame map. Unsupported transforms fail closed.
"""

import numpy as np


_FIXED = 1 << 16
_HOMOGENEOUS = 1 << 30
_MAX_SIDE = 3840
_MAX_PIXELS = 3840 * 2160
# Matrices act on image boundary coordinates, whose y axis points down.
_ROTATIONS = {
    (_FIXED, 0, 0, _FIXED): 0,
    (0, _FIXED, -_FIXED, 0): -90,
    (-_FIXED, 0, 0, -_FIXED): 180,
    (0, -_FIXED, _FIXED, 0): 90,
}


def rotation_ccw(matrix: tuple[int, ...], width: int, height: int) -> int:
    """Validate the entire DISPLAYMATRIX, returning PyAV's CCW convention.

    Accept only unit-scale rotations, without perspective, reflection or shear.
    Translation must be zero or the exact offset rebasing the rotated image
    boundary rectangle onto a positive canvas. No other translation is ignored.
    Pixel centres are then mapped by an exact permutation without interpolation.
    """
    if (type(width) is not int or type(height) is not int
            or not 1 <= width <= _MAX_SIDE or not 1 <= height <= _MAX_SIDE
            or width * height > _MAX_PIXELS):
        raise ValueError("Invalid source dimensions or frame budget")
    if (type(matrix) is not tuple or len(matrix) != 9
            or any(type(v) is not int for v in matrix)
            or matrix[2] != 0 or matrix[5] != 0 or matrix[8] != _HOMOGENEOUS):
        raise ValueError("Unsupported display matrix")
    angle = _ROTATIONS.get((matrix[0], matrix[1], matrix[3], matrix[4]))
    if angle is None:
        raise ValueError("Unsupported display orientation")
    offsets = {0: (0, 0), -90: (height, 0), 180: (width, height), 90: (0, width)}
    offset = tuple(v * _FIXED for v in offsets[angle])
    if (matrix[6], matrix[7]) not in ((0, 0), offset):
        raise ValueError("Unsupported display translation")
    return angle


def orient_bgr(frame: np.ndarray, matrix: tuple[int, ...]) -> np.ndarray:
    """Return an owned contiguous BGR uint8 frame; keep input bytes unchanged.

    Input must be a C-contiguous H×W×3 ndarray, up to 4K landscape/portrait.
    All rotations, including identity, return a separate allocation. The output
    contains exactly the same pixels and channel values, in display orientation.
    This does not certify the source, visual continuity or temporal support.
    """
    if (type(frame) is not np.ndarray or frame.dtype != np.uint8
            or frame.ndim != 3 or frame.shape[2] != 3 or not frame.flags.c_contiguous):
        raise ValueError("Expected contiguous BGR uint8")
    height, width = frame.shape[:2]
    angle = rotation_ccw(matrix, width, height)
    if angle == 0:
        return frame.copy()
    import cv2

    mode = {-90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
            90: cv2.ROTATE_90_COUNTERCLOCKWISE}[angle]
    return cv2.rotate(frame, mode)
