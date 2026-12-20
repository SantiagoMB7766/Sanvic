"""Experimental codec-tolerant foreground proposals for the generated lab."""

import argparse
import json
from fractions import Fraction as Q
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.offline_virtual_lab import observations
from tools.virtual_background import PROFILES, _cases, _inputs
from tools.virtual_tracking import TemporalBackgroundMask


def _gray(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _valid(image: np.ndarray) -> bool:
    return (isinstance(image, np.ndarray) and image.shape == (128, 160, 3)
            and image.dtype == np.uint8)


class CodecForegroundMask:
    """Fixed-camera proposal; pixel extrema are NOT certified geometry.

    Use a fixture-specific static gate patch and robust lower background
    check. Registration ambiguity is a rejection, not motion compensation.
    """

    def __init__(self, background: np.ndarray):
        if not _valid(background):
            raise ValueError("Expected a uint8 BGR fixture")
        self._gray = _gray(background)
        self._smooth = cv2.GaussianBlur(self._gray, (3, 3), 0).astype(np.float32)
        self._template = self._smooth[93:99, 96:106].copy()
        self._texture = float(self._template.std()) >= 5

    @property
    def reference_bytes(self) -> int:
        return self._gray.nbytes + self._smooth.nbytes + self._template.nbytes

    def __call__(self, image: np.ndarray) -> tuple[str, np.ndarray | None]:
        if not _valid(image):
            return "format", None
        if not self._texture:
            return "registration", None
        gray = _gray(image)
        smooth = cv2.GaussianBlur(gray, (3, 3), 0).astype(np.float32)
        lower = smooth[103:] - self._smooth[103:]
        offset = float(np.median(lower))
        error = np.abs(lower - offset)
        if abs(offset) > 20 or float(error.mean()) > 4 or float(cv2.blur(error, (5, 5)).max()) > 12:
            return "registration", None
        scores = cv2.matchTemplate(smooth[90:102, 93:109], self._template, cv2.TM_CCOEFF_NORMED)
        if not np.isfinite(scores).all():
            return "registration", None
        center = float(scores[3, 3])
        scores[3, 3] = -1
        if center < 0.85 or center - float(scores.max()) < 0.03:
            return "registration", None
        # Luminance differences suppress chroma ringing. This is a proposal,
        # not a certified silhouette: neither the threshold nor the codec
        # supplies a half-pixel bound. Only the upper fixture ROI is observed.
        residual = gray[:91].astype(np.float32) - self._gray[:91] - offset
        mask = np.zeros((128, 160), dtype=np.uint8)
        mask[:91] = (np.abs(residual) > 25) * 255
        return "ok", mask


CODECS = {"FFV1": "avi", "MJPG": "avi", "mp4v": "mp4", "VP80": "webm"}


def transport(frames: list[np.ndarray], codec: str, fps: int) -> list[np.ndarray]:
    """Round-trip a bounded generated clip, checking count and lossless bytes."""
    if (codec not in CODECS or type(fps) is not int or not 1 <= fps <= 60
            or not 1 <= len(frames) <= 4096 or not all(_valid(f) for f in frames)):
        raise ValueError("Invalid fixture transport")
    with TemporaryDirectory() as root:
        path = str(Path(root) / ("clip." + CODECS[codec]))
        writer = cv2.VideoWriter(path, cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*codec), fps, (160, 128))
        try:
            if not writer.isOpened():
                raise RuntimeError(f"{codec} encoder unavailable")
            for frame in frames:
                writer.write(frame)
        finally:
            writer.release()
        reader = cv2.VideoCapture(path, cv2.CAP_FFMPEG)
        result = []
        try:
            if not reader.isOpened():
                raise RuntimeError(f"{codec} decoder unavailable")
            for frame in frames:
                ok, image = reader.read()
                if not ok or not _valid(image):
                    raise RuntimeError("Missing or invalid decoded frame")
                if codec == "FFV1" and not np.array_equal(image, frame):
                    raise RuntimeError("Lossless frame mismatch")
                result.append(image)
            if reader.read()[0]:
                raise RuntimeError("Unexpected decoded frame")
        finally:
            reader.release()
        return result


def _measure(predicted, truth):
    """Score only after predictions; missed objects count as zero IoU."""
    observed = predicted is not None
    target = truth != 0
    mask = predicted != 0 if observed else np.zeros_like(target)
    union = int(np.count_nonzero(mask | target))
    intersection = int(np.count_nonzero(mask & target))
    error = None
    if mask.any() and target.any():
        a = cv2.boundingRect(mask.astype(np.uint8))
        b = cv2.boundingRect(target.astype(np.uint8))
        error = max(abs(x-y) for x, y in zip(
            (a[0], a[1], a[0]+a[2]-1, a[1]+a[3]-1),
            (b[0], b[1], b[0]+b[2]-1, b[1]+b[3]-1), strict=True))
    return dict(observed=observed, exact=observed and np.array_equal(mask, target),
                object_present=bool(target.any()), false_nonempty=bool(mask.any() and not target.any()),
                iou=intersection/union if union else None, extrema_error_px=error)


def experiment(codec: str = "FFV1") -> dict:
    """Same decoded input, independent empty reference, diagnostic masks only."""
    if codec not in CODECS:
        raise ValueError("Unsupported fixture codec")
    report = {}
    for profile in PROFILES:
        rows = {"strict": [], "codec": []}
        for seed, (scene, fps) in enumerate(_cases()):
            reference, frames = _inputs(scene, fps, profile, seed)
            empty, = transport([reference], codec, fps)
            decoded = transport([image for _, image in frames], codec, fps)
            frozen = {}
            for name in rows:
                start = process_time_ns()
                provider = (TemporalBackgroundMask(empty) if name == "strict" else
                            TemporalBackgroundMask(empty, mask_factory=CodecForegroundMask))
                predictions, latency = [], []
                for image in decoded:
                    before = perf_counter_ns()
                    predictions.append(provider(image))
                    latency.append(perf_counter_ns()-before)
                frozen[name] = predictions, latency, process_time_ns()-start, provider.reference_bytes
            # Only the evaluator sees the ideal silhouette, not the predictors.
            truth = [(pixels[:, :, 1] == 220).astype(np.uint8)*255
                     for _, pixels in observations(scene, tuple(Q(i, fps) for i in range(fps+1)))]
            for name, (predictions, latency, cpu, payload) in frozen.items():
                samples = [dict(status=status, latency_ns=ns, **_measure(mask, expected))
                           for (status, mask), expected, ns in zip(predictions, truth, latency, strict=True)]
                rows[name].append(dict(scene=scene.name, group=scene.group, fps=fps,
                                       cpu_ns=cpu, reference_bytes=payload, samples=samples))
        report[profile] = {}
        for name, clips in rows.items():
            samples = [s for row in clips for s in row["samples"]]
            objects = [s for s in samples if s["object_present"]]
            errors = [s["extrema_error_px"] for s in samples if s["extrema_error_px"] is not None]
            latency = sorted(s["latency_ns"] for s in samples)
            report[profile][name] = dict(
                clips=len(clips), frames=len(samples), observed=sum(s["observed"] for s in samples),
                complete_clips=sum(all(s["observed"] for s in row["samples"]) for row in clips),
                exact=sum(s["exact"] for s in samples),
                false_nonempty=sum(s["false_nonempty"] for s in samples),
                mean_object_iou=sum(s["iou"] or 0 for s in objects)/len(objects) if objects else None,
                max_observed_extrema_error_px=max(errors, default=None),
                cpu_ns=sum(row["cpu_ns"] for row in clips),
                p95_wall_ns=latency[(95*len(latency)+99)//100-1],
                reference_bytes=max(row["reference_bytes"] for row in clips),
                rows=clips)
    return dict(codec=codec, profiles=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codec", choices=tuple(CODECS), default="FFV1")
    print(json.dumps(experiment(parser.parse_args().codec), indent=2))
