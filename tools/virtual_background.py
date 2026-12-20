"""Fixed-background passage experiment; generated BGR only, no physical adoption."""

from dataclasses import asdict, replace
from fractions import Fraction as Q
import json
from time import process_time_ns

import numpy as np

from sanvic.offline_virtual_lab import Scene, fixtures, observations, render
from tools.virtual_passage import decide


class BackgroundMask:
    """Fixed-camera, empty-frame foreground proposal; no identity guarantee."""

    def __init__(self, background: np.ndarray, *, threshold: int = 24):
        if (not isinstance(background, np.ndarray) or background.shape != (128, 160, 3)
                or background.dtype != np.uint8 or type(threshold) is not int
                or not 1 <= threshold <= 255):
            raise ValueError("Expected a BGR fixture and positive integer threshold")
        self._background = background.astype(np.int16)
        self._background.flags.writeable = False
        self.threshold = threshold

    @property
    def reference_bytes(self) -> int:
        return self._background.nbytes

    def __call__(self, image: np.ndarray) -> tuple[str, np.ndarray | None]:
        if (not isinstance(image, np.ndarray) or image.shape != (128, 160, 3)
                or image.dtype != np.uint8):
            return "format", None
        delta = image.astype(np.int16) - self._background
        offset = np.rint(np.median(delta[91:], axis=(0, 1))).astype(np.int16)
        delta -= offset
        residual = np.max(np.abs(delta), axis=2)
        if np.any(residual[91:] > self.threshold):
            return "registration", None
        mask = np.zeros((128, 160), dtype=np.uint8)
        mask[:91] = (residual[:91] > self.threshold) * 255
        return "ok", mask


PROFILES = ("plain", "texture", "light", "distractor")
COLORS = ((180, 50, 175), (18, 180, 90), (165, 165, 20))


def _scene_pixels(pixels, background, color, shift=0, distractor=False):
    """Renderer only. Original ideal colors are not used in the provider."""
    image = background.copy()
    image[pixels[:, :, 1] == 100] = (120, 185, 140)
    image[pixels[:, :, 1] == 220] = color
    if distractor:
        image[20:40, 30:35] = (190, 185, 175)
    return (image.astype(np.int16) + shift).astype(np.uint8)


def _inputs(scene, fps, profile, seed):
    times = tuple(Q(i, fps) for i in range(fps+1))
    # Separate empty image from the same declared static camera; no object mask.
    empty = render(replace(scene, hidden_at=(Q(0),), camera_vx=Q(0)), Q(0))
    frames = list(observations(scene, times))
    if profile == "plain":
        return empty, frames
    rng = np.random.default_rng(seed)
    texture = rng.integers(35, 86, (128, 160, 3), dtype=np.uint8)
    color = COLORS[seed % len(COLORS)]
    reference = _scene_pixels(empty, texture, color)
    return reference, [
        (pts, _scene_pixels(pixels, texture, color,
                            (i % 5 - 2) * 5 if profile == "light" else 0,
                            profile == "distractor" and times[i] == Q(1, 2)))
        for i, (pts, pixels) in enumerate(frames)
    ]


def _cases():
    scenes = fixtures()
    return ([(s, 10) for s in scenes]
            + [(s, 1) for s in scenes if s.group == "time_pair"]
            + [(Scene("reverse", "scale_pair", x=Q(7, 5), vx=Q(-4, 5)), 10)])


def _summarize(rows, elapsed, reference_bytes):
    matched = sum(r["matched"] for r in rows)
    missed = sum(r["missed"] for r in rows)
    extra = sum(r["extra"] for r in rows)
    decided = sum(r["decided"] for r in rows)
    return dict(clips=len(rows), groups=len({r["group"] for r in rows}),
                frames=sum(r["fps"]+1 for r in rows),
                decided=decided, abstained=len(rows)-decided,
                coverage=decided/len(rows), matched=matched, missed=missed,
                extra=extra, wrong=sum(r["wrong"] for r in rows),
                precision=matched/(matched+extra) if matched+extra else None,
                recall=matched/(matched+missed) if matched+missed else None,
                process_cpu_ns=elapsed, reference_bytes=reference_bytes, rows=rows)


def experiment(*, temporal_provider=None):
    """Compare exact colors, luma, background and an opt-in temporal provider."""
    cases = _cases()
    frozen = {}
    for profile in PROFILES:
        predictions = {name: [] for name in ("exact", "luma", "background")}
        if temporal_provider is not None:
            predictions["temporal"] = []
        elapsed = dict.fromkeys(predictions, 0)
        reference_bytes = 0
        for seed, (scene, fps) in enumerate(cases):
            reference, frames = _inputs(scene, fps, profile, seed)
            for name in predictions:
                start = process_time_ns()
                provider = BackgroundMask(reference) if name == "background" else None
                if name == "temporal" and temporal_provider is not None:
                    provider = temporal_provider(reference)
                if provider is not None:
                    reference_bytes = max(reference_bytes, provider.reference_bytes)
                result = decide(frames, dimensions=(scene.scale/5, 2*scene.scale, scene.scale/5),
                                aligned=not (scene.tilt_rate or scene.yaw_rate),
                                persistent=True, luma=name == "luma", provider=provider)
                elapsed[name] += process_time_ns() - start
                predictions[name].append(result)
        frozen[profile] = (predictions, elapsed, reference_bytes)

    # Reference directions are not supplied to any predictor.
    expected = {"translation": (1,), "reverse": (-1,), "hidden_excursion": (1, -1),
                "occluded_translation": (1,), "scaled_no_gate": (), "still": (),
                "camera_motion": (), "partial": (), "tilt": (), "yaw": ()}
    report = {}
    for profile, (predictions, elapsed, reference_bytes) in frozen.items():
        report[profile] = {}
        for name, results in predictions.items():
            rows = []
            for (scene, fps), result in zip(cases, results, strict=True):
                truth = expected[scene.name]
                actual = tuple(event[0] for event in result.passages)
                remaining = actual
                matched = 0
                for direction in truth:
                    if direction in remaining:
                        matched += 1
                        remaining = remaining[remaining.index(direction)+1:]
                decided = result.status in ("passage", "no_contact")
                rows.append(dict(scene=scene.name, group=scene.group, fps=fps, **asdict(result),
                                 expected=truth, decided=decided, matched=matched,
                                 wrong=decided and actual != truth,
                                 missed=len(truth)-matched, extra=len(actual)-matched))
            report[profile][name] = _summarize(
                rows, elapsed[name], reference_bytes if name in ("background", "temporal") else 0)
    return report


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
