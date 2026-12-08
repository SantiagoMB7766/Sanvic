"""Bounded presentation cache; held boxes are never new model observations."""

from dataclasses import dataclass

import cv2
import numpy as np

from .cadence import _finite_number
from .detection import Detection
from .preview_contours import (
    FAST_MAX_CONTOURS, FAST_MAX_SIDE, MAX_CONTOURS, MAX_SIDE, approximate_contour,
)


@dataclass(frozen=True, slots=True)
class PreviewState:
    detections: tuple[Detection, ...] = ()
    age_seconds: float | None = None
    held: bool = False


class PreviewCache:
    """Retain one inference's metadata only, never frames, tracks or history.

    Expire against BOTH source and monotonic wall time: fast file replay cannot
    retain old boxes across video gaps, and slow live reads cannot renew them.
    An explicit empty inference clears immediately; None means no new inference.
    """

    def __init__(self, hold_seconds: float = 1.5, max_boxes: int = 50) -> None:
        if (
            not _finite_number(hold_seconds) or not 0 <= hold_seconds <= 5
            or type(max_boxes) is not int or not 1 <= max_boxes <= 300
        ):
            raise ValueError("Invalid preview hold time or box capacity")
        self.hold_seconds, self.max_boxes = hold_seconds, max_boxes
        self._detections: tuple[Detection, ...] = ()
        self._inference_time: tuple[float, float] | None = None
        self._previous_time: tuple[float, float] | None = None
        self._shape: tuple[int, int] | None = None

    def observe(
        self, detections: tuple[Detection, ...] | None,
        frame_size: tuple[int, int], timestamp: float, wall_time: float, *, reset: bool = False,
    ) -> PreviewState:
        """Validate before mutation; infer nothing and retain no caller frame."""
        if (
            type(reset) is not bool
            or not _finite_number(timestamp) or timestamp < 0
            or not _finite_number(wall_time) or wall_time < 0
            or type(frame_size) is not tuple or len(frame_size) != 2
            or any(type(v) is not int or v < 1 for v in frame_size)
            or (self._previous_time is not None and (
                timestamp < self._previous_time[0] or wall_time < self._previous_time[1]
            ))
        ):
            raise ValueError("Invalid preview geometry or monotonic clocks")
        if detections is not None:
            if not isinstance(detections, tuple) or len(detections) > self.max_boxes:
                raise ValueError("Preview detections exceed capacity or have invalid type")
            h, w = frame_size
            for d in detections:
                if (
                    not isinstance(d, Detection)
                    or not isinstance(d.label, str) or not 1 <= len(d.label) <= 64
                    or not d.label.isascii() or any(ord(c) < 32 for c in d.label)
                    or not _finite_number(d.score) or not 0 <= d.score <= 1
                    or type(d.box_xyxy) is not tuple or len(d.box_xyxy) != 4
                    or any(not _finite_number(v) for v in d.box_xyxy)
                    or not 0 <= d.box_xyxy[0] < d.box_xyxy[2] <= w
                    or not 0 <= d.box_xyxy[1] < d.box_xyxy[3] <= h
                ):
                    raise ValueError("Invalid preview detection")
        if reset or frame_size != self._shape:
            self._detections, self._inference_time = (), None
        self._shape, self._previous_time = frame_size, (timestamp, wall_time)
        fresh = detections is not None
        if fresh:
            self._detections = detections
            self._inference_time = (timestamp, wall_time)
        if self._inference_time is None:
            return PreviewState()
        age = max(timestamp - self._inference_time[0], wall_time - self._inference_time[1])
        if not fresh and age >= self.hold_seconds:
            self._detections, self._inference_time = (), None
            return PreviewState()
        return PreviewState(self._detections, age, not fresh)


class ContourCache:
    """Retain only polygons for the current PreviewCache observation, never pixels.

    PreviewCache owns the hold deadline and resets. An empty state, changed
    geometry or unrelated held observation clears this presentation cache.
    A fresh observation always recomputes, even if a detector reuses its tuple.
    """

    def __init__(self, *, profile: str = "standard") -> None:
        if profile not in ("standard", "fast", "balanced"):
            raise ValueError("Unknown visual contour profile")
        self._profile = profile
        self._source: tuple[Detection, ...] = ()
        self._shape: tuple[int, int] | None = None
        self._polygons: tuple[np.ndarray | None, ...] = ()

    def clear(self) -> None:
        self._source, self._shape, self._polygons = (), None, ()

    def resolve(self, view: np.ndarray, state: PreviewState) -> tuple[np.ndarray | None, ...]:
        if not state.detections or state.age_seconds is None:
            self.clear()
            return ()
        shape = view.shape[:2]
        if state.held:
            if self._source is not state.detections or self._shape != shape:
                self.clear()
            return self._polygons
        self.clear()
        if self._profile == "balanced":
            # Prefer people, preserving detector order inside each priority.
            # Keep original indices: other objects still receive rectangles.
            priority = [i for i, d in enumerate(state.detections) if d.class_id == 0]
            if len(priority) < FAST_MAX_CONTOURS:
                priority.extend(i for i, d in enumerate(state.detections) if d.class_id != 0)
            selected = priority[:FAST_MAX_CONTOURS]
            polygons: list[np.ndarray | None] = [None] * (max(selected) + 1)
            for i in selected:
                detection = state.detections[i]
                polygons[i] = approximate_contour(
                    view, detection.box_xyxy,
                    max_side=MAX_SIDE if detection.class_id == 0 else FAST_MAX_SIDE,
                )
            self._polygons = tuple(polygons)
        elif self._profile == "fast":
            self._polygons = tuple(
                approximate_contour(view, d.box_xyxy, max_side=FAST_MAX_SIDE)
                for d in state.detections[:FAST_MAX_CONTOURS]
            )
        else:
            self._polygons = tuple(
                approximate_contour(view, d.box_xyxy) for d in state.detections[:MAX_CONTOURS]
            )
        self._source, self._shape = state.detections, shape
        return self._polygons


def draw_overlay(
    view: np.ndarray, state: PreviewState, *, contours: bool = False,
    contour_cache: ContourCache | None = None,
) -> None:
    """Draw on the preview copy; held geometry is explicitly historical."""
    h, w = view.shape[:2]
    # Compute before drawing any labels or boxes, so graphics cannot seed a mask.
    if not contours:
        if contour_cache is not None:
            contour_cache.clear()
        polygons = ()
    elif contour_cache is not None:
        polygons = contour_cache.resolve(view, state)
    else:
        polygons = tuple(
            approximate_contour(view, d.box_xyxy) for d in state.detections[:MAX_CONTOURS]
        ) if not state.held else ()
    for i, d in enumerate(state.detections):
        x1, y1, x2, y2 = (round(v) for v in d.box_xyxy)
        polygon = polygons[i] if i < len(polygons) else None
        if polygon is None:
            cv2.rectangle(view, (x1, y1), (x2, y2), (0, 200, 255), 2)
        else:
            color = (160, 160, 160) if state.held else (0, 200, 255)
            cv2.polylines(view, [polygon], True, color, 2)
        text = f"{d.label} score={d.score:.2f}"
        if polygon is not None:
            text += " contorno previo" if state.held else " contorno aprox."
        (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, .55, 1)
        left = min(max(0, x1), max(0, w - tw - 8))
        bottom = min(h - 1, max(th + 6, y1 - 5))
        cv2.rectangle(view, (left, max(0, bottom - th - 6)),
                      (min(w - 1, left + tw + 8), min(h - 1, bottom + baseline)), (20, 20, 20), -1)
        cv2.putText(view, text, (left + 4, bottom - 2), cv2.FONT_HERSHEY_SIMPLEX,
                    .55, (0, 220, 255), 1, cv2.LINE_AA)
    age = (f"Analisis hace {state.age_seconds:.1f}s" if state.age_seconds is not None
           else "Esperando analisis")
    message = f"{age} | score sin calibrar"
    if state.held and state.detections:
        message += " | retenido"
    cv2.putText(view, message, (8, min(52, h - 1)), cv2.FONT_HERSHEY_SIMPLEX,
                .45, (255, 255, 255), 1, cv2.LINE_AA)
