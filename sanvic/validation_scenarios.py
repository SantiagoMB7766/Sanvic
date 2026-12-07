"""Grouped synthetic validation/test corpus; geometry never uses model output."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
import re

import cv2
import numpy as np

from .object_dataset import validate_session
from .object_evaluation import Box, ObjectBox
from .synthetic import object_scene_reference, stop_sign_frame


PATTERNS = ("negative", "distractor", "single", "repeat", "gap")
FRAMES, FPS = 100, 25
SHIFTS = ((-60, -30), (-30, -18), (0, -6), (30, 6), (60, 18), (90, 30))
JUMPS = (28, 32, 36, 30, 34, 38)


@dataclass(frozen=True, slots=True)
class ValidationCase:
    group: int
    pattern: str

    def __post_init__(self) -> None:
        if (
            type(self.group) is not int
            or not 0 <= self.group < 6
            or self.pattern not in PATTERNS
        ):
            raise ValueError("Invalid validation corpus case")

    @property
    def session_id(self) -> str:
        return f"v{self.group:02}-{self.pattern}"

    @property
    def group_id(self) -> str:
        return f"drawn-scene-{self.group:02}"

    @property
    def partition(self) -> str:
        return "validation" if self.group < 3 else "test"

    @property
    def spans(self) -> tuple[tuple[int, int], ...]:
        if self.pattern in ("negative", "distractor"):
            return ()
        if self.pattern == "gap":
            return ((22, 74),)
        length = 6 + 2 * (self.group % 4)
        if self.pattern == "single":
            return ((18 + self.group, 18 + self.group + length),)
        length = 6 + self.group % 3
        return (
            (14 + self.group, 14 + self.group + length),
            (47 + self.group, 47 + self.group + length),
        )

    def reference(self, index: int) -> tuple[ObjectBox, ...]:
        if type(index) is not int or not 0 <= index < FRAMES:
            raise ValueError("Frame outside validation case")
        if not any(start <= index < end for start, end in self.spans):
            return ()
        box = object_scene_reference("static", 0)[0].box
        dx, dy = SHIFTS[self.group]
        return (
            ObjectBox(
                11,
                Box(
                    box.x1 + dx / 640,
                    box.y1 + dy / 640,
                    box.x2 + dx / 640,
                    box.y2 + dy / 640,
                ),
            ),
        )


def validation_cases() -> tuple[ValidationCase, ...]:
    return tuple(
        sorted(
            (ValidationCase(g, p) for g in range(6) for p in PATTERNS),
            key=lambda case: case.session_id,
        )
    )


def contrast_ids() -> frozenset[str]:
    return frozenset(
        ValidationCase(g, p).session_id
        for g in (3, 5)
        for p in ("negative", "single", "repeat")
    )


def validation_frames(case: ValidationCase) -> Iterator[tuple[float, np.ndarray]]:
    """Two templates and one current frame, not a decoded-video history.

    Remap the drawing to [40,215] so global shifts up to 38 do not clip. The
    group-specific texture/translation makes renamed identical clips detectable.
    """
    y, x = np.ogrid[:640, :640]
    texture = (
        160
        + case.group * 3
        + 10 * ((x // (40 + case.group * 3) + y // (35 + case.group * 2)) % 2)
    )
    background = np.repeat(texture.astype(np.uint8)[:, :, None], 3, axis=2)
    drawn = stop_sign_frame()
    mask = np.any(drawn != 235, axis=2).astype(np.uint8)
    remapped = (40 + (drawn.astype(np.uint16) * 175 + 127) // 255).astype(np.uint8)
    dx, dy = SHIFTS[case.group]
    transform = np.float32([[1, 0, dx], [0, 1, dy]])
    moved = cv2.warpAffine(remapped, transform, (640, 640), flags=cv2.INTER_NEAREST)
    moved_mask = cv2.warpAffine(
        mask, transform, (640, 640), flags=cv2.INTER_NEAREST
    ).astype(bool)
    target = background.copy()
    target[moved_mask] = moved[moved_mask]
    del drawn, mask, remapped, moved, moved_mask, texture, x, y
    spans = case.spans
    for index in range(FRAMES):
        offset = JUMPS[case.group] if (index // 8) % 2 else 0
        present = any(start <= index < end for start, end in spans)
        image = cv2.add(target if present else background, (offset, offset, offset, 0))
        if case.pattern in ("distractor", "repeat"):
            left = 20 + (index * (7 + case.group)) % 400
            cv2.rectangle(image, (left, 540), (left + 100, 610), (90, 180, 90), -1)
        timestamp = index / FPS + (1.4 if case.pattern == "gap" and index >= 50 else 0)
        yield timestamp, image


def validate_partition_manifest(rows: Sequence[dict]) -> dict:
    """Reject ID/group leakage and renamed byte-identical streams, not certify IID.

    The hash must describe timestamps and rendered bytes, without session IDs.
    The caller supplies group membership; its semantic correctness is not proved.
    """
    if not isinstance(rows, Sequence) or not 1 <= len(rows) <= 512:
        raise ValueError("Invalid partition manifest capacity")
    ids, groups, hashes = set(), {}, set()
    result = {"validation": 0, "test": 0}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "session_id",
            "group_id",
            "partition",
            "stream_sha256",
        }:
            raise ValueError("Invalid partition manifest schema")
        validate_session(row["session_id"])
        validate_session(row["group_id"])
        part = row["partition"]
        digest = row["stream_sha256"]
        if (
            not isinstance(part, str)
            or part not in result
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise ValueError("Invalid partition or rendered-stream fingerprint")
        if row["session_id"] in ids or digest in hashes:
            raise ValueError("Duplicate session or renamed identical rendered stream")
        if groups.setdefault(row["group_id"], part) != part:
            raise ValueError("A scene group occurs in both partitions")
        ids.add(row["session_id"])
        hashes.add(digest)
        result[part] += 1
    return {"cases": result, "groups": groups, "byte_identical_streams": False}
