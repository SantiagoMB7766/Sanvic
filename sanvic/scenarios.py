"""Phase/duration/background fixtures with labels from renderer geometry."""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from .object_evaluation import ObjectBox
from .synthetic import OBJECT_FPS, object_scene_reference, stop_sign_frame


BACKGROUNDS = ("static", "flicker")
DURATIONS = (2, 5, 10, 25)
SCENARIO_FRAMES = 100


@dataclass(frozen=True, slots=True)
class Scenario:
    phase: int
    duration_frames: int
    background: str

    def __post_init__(self) -> None:
        if (
            type(self.phase) is not int
            or not 0 <= self.phase < OBJECT_FPS
            or type(self.duration_frames) is not int
            or not 1 <= self.duration_frames <= 50
            or self.background not in BACKGROUNDS
        ):
            raise ValueError("Invalid bounded presence scenario")

    @property
    def session_id(self) -> str:
        return f"{self.background}-d{self.duration_frames:02}-p{self.phase:02}"

    @property
    def onset_frame(self) -> int:
        return 10 + self.phase

    def present(self, index: int) -> bool:
        if type(index) is not int or not 0 <= index < SCENARIO_FRAMES:
            raise ValueError("Frame outside scenario scope")
        return self.onset_frame <= index < self.onset_frame + self.duration_frames

    def reference(self, index: int) -> tuple[ObjectBox, ...]:
        return object_scene_reference("static", index) if self.present(index) else ()


def scenarios() -> tuple[Scenario, ...]:
    return tuple(
        sorted(
            (
                Scenario(p, d, b)
                for b in BACKGROUNDS
                for d in DURATIONS
                for p in range(OBJECT_FPS)
            ),
            key=lambda case: case.session_id,
        )
    )


def neural_subset() -> frozenset[str]:
    """Predeclared endpoints, short/long duration and both backgrounds; no fitting."""
    return frozenset(
        Scenario(p, d, b).session_id
        for b in BACKGROUNDS
        for d in (5, 25)
        for p in (0, 24)
    )


def scenario_frames(case: Scenario) -> Iterator[tuple[float, np.ndarray]]:
    drawn = stop_sign_frame()
    background_mask = np.all(drawn == 235, axis=2)
    for index in range(SCENARIO_FRAMES):
        shade = 190 if case.background == "flicker" and (index // 5) % 2 else 235
        if case.present(index):
            image = drawn.copy()
            image[background_mask] = shade
        else:
            image = np.full_like(drawn, shade)
        yield index / OBJECT_FPS, image
