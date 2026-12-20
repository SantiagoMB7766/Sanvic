"""One generated YOLOX cycle, retaining the actual input and FP32 output."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import sqlite3
from unittest.mock import patch

import cv2
import numpy as np

from sanvic import detection as det
from sanvic.synthetic import stop_sign_frame
from tools.physical_host_preflight import checkout_revision


def environment() -> dict:
    """Public, bounded environment fields; never export paths or host names."""
    return dict(revision=checkout_revision(), system=platform.system(), release=platform.release(),
                machine=platform.machine(), cpus=os.cpu_count(), python=platform.python_version(),
                sqlite=sqlite3.sqlite_version, numpy=np.__version__, opencv=cv2.__version__,
                features=cv2.getCPUFeaturesLine(), optimized=cv2.useOptimized(),
                threads=cv2.getNumThreads(), opencl=cv2.ocl.useOpenCL(),
                build=[s.strip() for s in cv2.getBuildInformation().splitlines()
                       if s.strip().startswith(("Parallel framework:", "Baseline:", "Dispatched code",
                                                "Intel IPP:", "OpenCL:", "Version control:"))])


def probe(path: Path, output: Path) -> None:
    """Use the production adapter once per frame. Capture before decoding."""
    cv2.setNumThreads(0)
    cv2.ocl.setUseOpenCL(False)
    if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
        raise RuntimeError("Serial CPU required")
    output.mkdir()
    model = det.YoloXDetector(path)
    sign = stop_sign_frame()
    frames = []
    cycle = bytearray()
    prepare, decode, suppress = det.prepare_input, det.decode_output, det._nms

    def keep_input(image):
        blob, scales = prepare(image)
        row.update(scales=scales, blob=sha256(blob.tobytes()).hexdigest(),
                   shape=blob.shape, dtype=str(blob.dtype))
        return blob, scales

    def keep_candidates(boxes, classes, limit, threshold):
        kept = suppress(boxes, classes, limit, threshold)
        row.update(boxes=boxes.tolist(), classes=classes.tolist(), kept=[int(k) for k in kept])
        return kept

    def keep_raw(raw, size, scales, settings):
        np.save(output / f"{index}.npy", raw, allow_pickle=False)
        row.update(raw=sha256(raw.tobytes()).hexdigest(), size=size)
        return decode(raw, size, scales, settings)

    for index, image in enumerate((np.zeros_like(sign), sign, np.roll(sign, 64, axis=1))):
        image.setflags(write=False)
        row = dict(bgr=sha256(image.tobytes()).hexdigest(), image_shape=image.shape,
                   image_type=str(image.dtype), kept=[], boxes=[], classes=[])
        with patch.object(det, "prepare_input", keep_input), patch.object(det, "decode_output", keep_raw), \
                patch.object(det, "_nms", keep_candidates):
            rows = [asdict(d) for d in model.detect(image)]
        row["detections"] = rows
        frames.append(row)
        cycle.extend(json.dumps(rows, sort_keys=True, allow_nan=False).encode() + b"\n")
    report = dict(environment=environment(), model=model.metadata(), frames=frames,
                  output_sha256=sha256(cycle * 20).hexdigest())
    (output / "probe.json").write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
    print(report["output_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    probe(args.model, args.out)
