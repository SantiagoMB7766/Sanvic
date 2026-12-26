"""Exact pixel crops of already authorized and oriented offline frames.

The rectangle and authorization are external inputs, not privacy decisions.
No source, decoder, filesystem, person detector or model is opened here.
"""

from dataclasses import dataclass

import numpy as np

from .images import bgr_frame_size
from .object_evaluation import Box


_MAX_SIDE = 3840
_MAX_PIXELS = 3840 * 2160


@dataclass(frozen=True, slots=True)
class ReviewedCrop:
    """Half-open rectangle in oriented source pixel-boundary coordinates."""

    source_width: int
    source_height: int
    left: int
    top: int
    right: int
    bottom: int

    def __post_init__(self) -> None:
        values = (self.source_width, self.source_height, self.left,
                  self.top, self.right, self.bottom)
        if (any(type(v) is not int for v in values)
                or not 1 <= self.source_width <= _MAX_SIDE
                or not 1 <= self.source_height <= _MAX_SIDE
                or self.source_width * self.source_height > _MAX_PIXELS
                or not 0 <= self.left < self.right <= self.source_width
                or not 0 <= self.top < self.bottom <= self.source_height):
            raise ValueError("Invalid source dimensions or reviewed rectangle")

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def extract(self, frame: np.ndarray) -> np.ndarray:
        """Return owned contiguous pixels, without a view of the full source."""
        if type(frame) is not np.ndarray or not frame.flags.c_contiguous:
            raise ValueError("Expected contiguous source BGR frame")
        if bgr_frame_size(frame) != (self.source_height, self.source_width):
            raise ValueError("Source frame does not match reviewed dimensions")
        # A contiguous slice could still retain the original via its base.
        # Always copy, including the whole-frame and single-row cases.
        return frame[self.top:self.bottom, self.left:self.right].copy(order="C")

    def _bounds(self) -> Box:
        return Box(self.left / self.source_width, self.top / self.source_height,
                   self.right / self.source_width, self.bottom / self.source_height)

    def to_source_box(self, box: Box) -> Box:
        """Map a reviewed crop-normalized visible box to the oriented source."""
        if type(box) is not Box:
            raise ValueError("Expected a validated crop box")
        bounds = self._bounds()

        def scale(value: float, lower: float, upper: float) -> float:
            if value == 0:
                return lower
            if value == 1:
                return upper
            return lower + value * (upper - lower)

        return Box(scale(box.x1, bounds.x1, bounds.x2),
                   scale(box.y1, bounds.y1, bounds.y2),
                   scale(box.x2, bounds.x1, bounds.x2),
                   scale(box.y2, bounds.y1, bounds.y2))

    def to_crop_box(self, box: Box) -> Box:
        """Map only boxes wholly inside the crop; never invent clipped labels."""
        if type(box) is not Box:
            raise ValueError("Expected a validated source box")
        bounds = self._bounds()
        if not (bounds.x1 <= box.x1 < box.x2 <= bounds.x2
                and bounds.y1 <= box.y1 < box.y2 <= bounds.y2):
            raise ValueError("Source box is not wholly within reviewed rectangle")
        dx, dy = bounds.x2 - bounds.x1, bounds.y2 - bounds.y1
        return Box((box.x1 - bounds.x1) / dx, (box.y1 - bounds.y1) / dy,
                   (box.x2 - bounds.x1) / dx, (box.y2 - bounds.y1) / dy)
