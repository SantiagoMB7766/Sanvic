"""Generated video clips only. No private inputs, detector, wire events or training."""

import argparse
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from fractions import Fraction as Q
from hashlib import sha256
import json
from math import ceil, floor
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from sanvic.offline_material_support import material_support
from sanvic.offline_motion_envelope import MotionSample
from sanvic.offline_virtual_lab import (
    GATE_DEPTH, GATE_X, Point, Scene, fixtures, observations, upright_box_support,
)

UM = 1_000_000
SECOND = 1_000_000_000


@dataclass(frozen=True)
class Decision:
    status: str
    # Direction and outer time bracket. Never claim uniqueness or simultaneity.
    passages: tuple[tuple[int, int, int], ...] = ()


def _sample(i, pts, bounds, offset=0):
    lo, hi = bounds
    return MotionSample(i, pts, (floor((lo-offset)*UM), ceil((hi-offset)*UM)))


def _masks(image, luma):
    if not luma:
        return (cv2.inRange(image, (100,)*3, (100,)*3),
                cv2.inRange(image, (0, 220, 0), (0, 220, 0)))
    # In this renderer the complete upright object is at y <= 90 and
    # the gate lies below it. Midpoints to black for Y=100 and Y=129.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    line = cv2.threshold(gray, 50, 255, cv2.THRESH_BINARY)[1]
    line[:91] = 0
    mask = cv2.threshold(gray, 64, 255, cv2.THRESH_BINARY)[1]
    mask[91:] = 0
    return line, mask


def decide(frames: Iterable[tuple[int, np.ndarray]], *, dimensions: Point,
           aligned: bool, persistent: bool, luma: bool = False,
           provider: Callable[[np.ndarray], tuple[str, np.ndarray | None]] | None = None) -> Decision:
    """One second in the fixed fixture camera, with external design assumptions.

    No scene name, trajectory, truth or outcome is supplied. The caller must
    guarantee a complete upright axis-aligned box and continuous identity,
    constant depth and |vx| <= 4 m/s, including between frames.
    """
    if provider is not None and luma:
        raise ValueError("Select one visual provider")
    if aligned is not True or persistent is not True:
        return Decision("unsupported")
    normal, tangent = [], []
    previous = None
    gate = np.zeros((128, 160), dtype=np.uint8)
    # Fixed projections of the fixture gate at depths 7 and 9 metres.
    cv2.line(gate, (103, 95), (98, 94), 255, 1)
    for i, (pts, image) in enumerate(frames):
        if (i >= 4096 or type(pts) is not int or not 0 <= pts <= SECOND
                or (previous is None and pts != 0)
                or (previous is not None and not 0 < pts-previous <= SECOND//10)):
            return Decision("clock")
        previous = pts
        if not isinstance(image, np.ndarray) or image.shape != (128, 160, 3) or image.dtype != np.uint8:
            return Decision("format")
        if provider is None:
            line, mask = _masks(image, luma)
            if not np.array_equal(line, gate):
                return Decision("registration")
        else:
            status, mask = provider(image)
            if status != "ok":
                return Decision(status)
            if (not isinstance(mask, np.ndarray) or mask.shape != (128, 160)
                    or mask.dtype != np.uint8):
                return Decision("format")
        count, _ = cv2.connectedComponents(mask)
        if count != 2:
            return Decision("missing" if count == 1 else "association")
        x, y, w, h = cv2.boundingRect(mask)
        support = upright_box_support((x, y, x+w-1, y+h-1), dimensions)
        if support is None:
            return Decision("geometry")
        normal.append(_sample(i, pts, support.center_x, GATE_X))
        tangent.append(_sample(i, pts, support.center_depth))
    if previous != SECOND:
        return Decision("clock")

    rx, rz = (ceil(dimensions[k]*UM/2) for k in (0, 2))

    def solve(start, stop):
        return material_support(
            tuple(normal[start:stop]), tuple(tangent[start:stop]),
            segment_um=tuple(int(z*UM) for z in GATE_DEPTH),
            normal_speed_um_s=4*UM, tangent_speed_um_s=0,
            max_gap_ns=SECOND//10, radii_um=(rx, rz),
        )

    full = solve(0, len(normal))
    if full.status != "bounded":
        return Decision(full.status)
    if not full.windows_ns:
        return Decision("no_contact")
    # Use disjoint interiors, splitting at a strict side, to retain returns.
    events = []
    last = side = None
    for i, row in enumerate(normal):
        lo, hi = row.bounds_um
        current = -1 if hi < -rx else 1 if lo > rx else None
        if current is None:
            continue
        if side is not None and current != side:
            part = solve(last, i+1)
            if part.forced_direction != current:
                return Decision("ambiguous")
            events.append((current, floor(part.windows_ns[0][0]), ceil(part.windows_ns[-1][1])))
        last, side = i, current
    return Decision("passage", tuple(events)) if events else Decision("ambiguous")


def _replay(path, scene, fps, codec, stats):
    times = tuple(Q(i, fps) for i in range(fps+1))
    writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*codec),
                             fps, (160, 128))
    checks = []
    try:
        if not writer.isOpened():
            raise RuntimeError(f"{codec} encoder unavailable")
        for pts, pixels in observations(scene, times):
            line, mask = _masks(pixels, False)
            checks.append((pts, sha256(pixels).digest(), sha256(line).digest(), sha256(mask).digest()))
            writer.write(pixels)
    finally:
        writer.release()
    reader = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        for pts, digest, gate_digest, mask_digest in checks:
            ok, pixels = reader.read()
            if not ok or (codec == "FFV1" and sha256(pixels).digest() != digest):
                raise RuntimeError("Missing or altered frame")
            # Diagnostics only. No original masks or comparisons enter decide.
            line, mask = _masks(pixels, codec != "FFV1")
            stats["identical_bgr"] += sha256(pixels).digest() == digest
            stats["identical_gate"] += sha256(line).digest() == gate_digest
            stats["identical_object"] += sha256(mask).digest() == mask_digest
            yield pts, pixels
        if reader.read()[0]:
            raise RuntimeError("Unexpected frame")
    finally:
        reader.release()


def experiment(codec: str = "FFV1") -> dict:
    """Compare frozen clip predictions against analytic fixture outcomes."""
    extensions = {"FFV1": "avi", "MJPG": "avi", "mp4v": "mp4", "VP80": "webm"}
    if codec not in extensions:
        raise ValueError("Unsupported fixture codec")
    stats = dict(identical_bgr=0, identical_gate=0, identical_object=0)
    scenes = fixtures()
    cases = [(s, 10) for s in scenes] + [(s, 1) for s in scenes if s.group == "time_pair"]
    cases.append((Scene("reverse", "scale_pair", x=Q(7, 5), vx=Q(-4, 5)), 10))
    predictions = []
    with TemporaryDirectory() as root:
        for i, (s, fps) in enumerate(cases):
            path = Path(root)/f"{i}.{extensions[codec]}"
            frames = _replay(path, s, fps, codec, stats)
            result = decide(frames, dimensions=(s.scale/5, 2*s.scale, s.scale/5),
                            aligned=not (s.tilt_rate or s.yaw_rate), persistent=True, luma=codec != "FFV1")
            # Finish byte/EOF checks even after early abstention.
            for _ in frames:
                pass
            predictions.append(result)
    frozen = tuple(predictions)
    digest = sha256(json.dumps([asdict(d) for d in frozen], sort_keys=True).encode()).hexdigest()
    reference = {
        "translation": (1,), "reverse": (-1,), "hidden_excursion": (1, -1),
        "occluded_translation": (1,), "scaled_no_gate": (), "still": (),
        "camera_motion": (), "partial": (), "tilt": (), "yaw": (),
    }
    rows = []
    for (s, fps), result in zip(cases, frozen, strict=True):
        expected = reference[s.name]
        actual = tuple(e[0] for e in result.passages)
        decided = result.status in ("passage", "no_contact")
        # Ordered one-to-one matching of directions. Each reference contains
        # at most two passages. Timing is checked separately in the tests.
        matched = 0
        remaining = actual
        for direction in expected:
            if direction in remaining:
                matched += 1
                remaining = remaining[remaining.index(direction)+1:]
        rows.append(dict(scene=s.name, group=s.group, fps=fps, **asdict(result),
                         expected=expected, decided=decided,
                         wrong=decided and actual != expected,
                         missed=len(expected)-matched, extra=len(actual)-matched))
    by_group = {}
    for row in rows:
        counts = by_group.setdefault(row["group"], dict(clips=0, decided=0, wrong=0, missed=0, extra=0))
        counts["clips"] += 1
        for key in ("decided", "wrong", "missed", "extra"):
            counts[key] += row[key]
    return dict(codec=codec, **stats, predictions_sha256=digest,
                clips=len(rows), groups=len({r["group"] for r in rows}),
                frames=sum(fps+1 for _, fps in cases),
                decided=sum(r["decided"] for r in rows), wrong=sum(r["wrong"] for r in rows),
                expected=sum(len(r["expected"]) for r in rows),
                missed=sum(r["missed"] for r in rows), extra=sum(r["extra"] for r in rows),
                by_group=by_group, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codec", choices=("FFV1", "MJPG", "mp4v", "VP80"), default="FFV1")
    print(json.dumps(experiment(parser.parse_args().codec), indent=2))
