"""Causal foreground association for the generated fixed-camera passage lab."""

from math import hypot

import cv2
import numpy as np

from sanvic.offline_flow_consistency import flow_step
from tools.virtual_background import BackgroundMask


class TemporalBackgroundMask:
    """Select an observed component, never synthesize its silhouette.

    One instance per clip. The displacement/shape limits are fixture hypotheses,
    not bounds for physical video. A lost association is terminal. Extra distant
    components are tolerated only with a unique reachable component and LK
    agreement; neither test establishes physical identity.
    """

    def __init__(self, background: np.ndarray, *, mask_factory=BackgroundMask):
        self._provider = mask_factory(background)
        self._gray: np.ndarray | None = None
        self._center: tuple[float, float] | None = None
        self._size: tuple[int, int] | None = None
        self._lost = False

    @property
    def reference_bytes(self) -> int:
        return self._provider.reference_bytes

    def _reject(self, reason: str) -> tuple[str, None]:
        self._lost = True
        self._gray = None
        self._center = None
        self._size = None
        return reason, None

    def __call__(self, image: np.ndarray) -> tuple[str, np.ndarray | None]:
        if self._lost:
            return "association_lost", None
        status, mask = self._provider(image)
        if status != "ok" or mask is None:
            return self._reject(status)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        if count == 1:
            return self._reject("missing")
        if count > 65:
            return self._reject("association")
        # Bounding-box centers rather than centroids: the geometry consumer
        # observes silhouette extrema, and no inferred point enters it.
        centers = [(float(x)+(int(w)-1)/2, float(y)+(int(h)-1)/2)
                   for x, y, w, h, _ in stats[1:]]
        previous = self._center
        if previous is None:
            if count != 2:
                return self._reject("association")
            selected = 1
        else:
            reachable = [i for i, point in enumerate(centers, 1)
                         if hypot(point[0]-previous[0], point[1]-previous[1]) <= 12]
            if len(reachable) != 1:
                return self._reject("association")
            selected = reachable[0]
            w, h = map(int, stats[selected, 2:4])
            if self._size is None or any(abs(a-b) > 2 for a, b in zip((w, h), self._size)):
                return self._reject("geometry")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        center = centers[selected-1]
        if count > 2:
            if self._gray is None or previous is None:
                return self._reject("association")
            step = flow_step(self._gray, gray, previous, max_displacement_px=12,
                             max_cycle_error_px=1.5, min_eigenvalue=0.0001)
            if step.center is None or hypot(step.center[0]-center[0], step.center[1]-center[1]) > 2:
                return self._reject("association")
        self._gray, self._center = gray, center
        self._size = tuple(map(int, stats[selected, 2:4]))
        return "ok", mask if count == 2 else (labels == selected).astype(np.uint8)*255


def experiment() -> dict:
    """Run the same frozen comparison as the background provider."""
    from tools.virtual_background import experiment as compare

    return compare(temporal_provider=TemporalBackgroundMask)


if __name__ == "__main__":
    import json

    print(json.dumps(experiment(), indent=2))
