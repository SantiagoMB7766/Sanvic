"""Shared contracts for decoded local video frames."""

import numpy as np


def bgr_frame_size(frame: np.ndarray) -> tuple[int, int]:
    """Validate a nonempty uint8 BGR frame and return (height, width)."""
    if (
        not isinstance(frame, np.ndarray)
        or frame.dtype != np.uint8
        or frame.ndim != 3
        or frame.shape[2] != 3
        or frame.shape[0] == 0
        or frame.shape[1] == 0
    ):
        raise ValueError("Expected a nonempty uint8 BGR frame with three channels")
    return frame.shape[0], frame.shape[1]
