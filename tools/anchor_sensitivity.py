"""Reproduce the fixed sparse-anchor development diagnostic on trusted local inputs."""

import argparse
import csv
import itertools
import json
import math
import statistics
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

FRAMES = (4, 8, 11)
WINDOWS = tuple(f"W{i:02}" for i in range(1, 9))
OFFSETS = tuple(itertools.product((-2, 0, 2), repeat=2))
RADII = (0, 1, 2, 4)


def _read_labels(path):
    labels = {}
    with open(path, newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            key = row["window"], int(row["frame_in_window"])
            if key in labels or key[0] not in WINDOWS or key[1] not in FRAMES:
                raise ValueError("Unexpected or duplicate reference")
            w, h = int(row["crop_width_px"]), int(row["crop_height_px"])
            x, y = float(row["x0"]), float(row["y0"])
            if (row["state"] != "visible" or x != float(row["x1"])
                    or y != float(row["y1"]) or not (0 <= x < w and 0 <= y < h)):
                raise ValueError("Expected a visible point inside the crop")
            labels[key] = ((x, y), (h, w))
    if set(labels) != set(itertools.product(WINDOWS, FRAMES)):
        raise ValueError("Incomplete reference schedule")
    return labels


def _step(a, b, center):
    h, w = a.shape
    x, y = center
    if not (11 <= x < w-11 and 11 <= y < h-11):
        return None
    params = dict(winSize=(21, 21), maxLevel=2,
                  criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 30, .01),
                  flags=cv2.OPTFLOW_LK_GET_MIN_EIGENVALS, minEigThreshold=.0001)
    p = np.array([[[x, y]]], dtype=np.float32)
    q, status, eig = cv2.calcOpticalFlowPyrLK(a, b, p, None, **params)
    if q is None or status is None or not status.item() or not np.isfinite(q).all():
        return None
    if eig is None or not np.isfinite(eig.item()) or eig.item() < .0001:
        return None
    fx, fy = map(float, q.reshape(2))
    if not (11 <= fx < w-11 and 11 <= fy < h-11) or math.hypot(fx-x, fy-y) > 32:
        return None
    back, status, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **params)
    if back is None or status is None or not status.item() or not np.isfinite(back).all():
        return None
    if math.dist(tuple(map(float, back.reshape(2))), center) > 1.5:
        return None
    return fx, fy


def _predict(frames, seed, *, direct=False):
    point, prev = seed, 4
    for i in (8, 11):
        if direct:
            q = _step(frames[4], frames[i], seed)
        elif point is None:
            q = None
        else:
            q = _step(frames[prev], frames[i], point)
        yield q
        point, prev = q, i


def _bounds(point, label, radius):
    if point is None:
        return None
    (x, y), (h, w) = label
    x0, y0, x1, y1 = max(0, x-radius), max(0, y-radius), min(w-1, x+radius), min(h-1, y+radius)
    lo = math.hypot(max(x0-point[0], 0, point[0]-x1), max(y0-point[1], 0, point[1]-y1))
    hi = math.hypot(max(abs(point[0]-x0), abs(point[0]-x1)), max(abs(point[1]-y0), abs(point[1]-y1)))
    return lo, hi


def _summary(bounds):
    counts = dict(within=0, outside=0, indeterminate=0, omitted=0)
    valid = []
    for bound in bounds:
        if bound is None:
            counts["omitted"] += 1
        else:
            lo, hi = bound
            counts["within" if hi <= 6 else "outside" if lo > 6 else "indeterminate"] += 1
            valid.append(bound)
    return {"opportunities": len(bounds), **counts,
            "mean_lower_px_admitted": statistics.mean(x[0] for x in valid) if valid else None,
            "mean_upper_px_admitted": statistics.mean(x[1] for x in valid) if valid else None}


def run(package, annotations):
    """Fixed development experiment, one window in memory; no per-frame export."""
    labels = _read_labels(annotations)
    radii = {r: [] for r in RADII}
    offsets = {o: [] for o in OFFSETS}
    direct = []
    with zipfile.ZipFile(package) as archive:
        names = archive.namelist()
        for w in WINDOWS:
            frames = {}
            for i in FRAMES:
                name = f"{w}/{i:02}.png"
                if names.count(name) != 1:
                    raise ValueError("Missing or duplicate crop")
                image = cv2.imdecode(np.frombuffer(archive.read(name), np.uint8), cv2.IMREAD_GRAYSCALE)
                if image is None or image.shape != labels[w, i][1]:
                    raise ValueError("Crop dimensions disagree with reference")
                frames[i] = image
            if len({im.shape for im in frames.values()}) != 1:
                raise ValueError("Crop dimensions change within a window")
            seed = labels[w, 4][0]
            for dx, dy in OFFSETS:
                predictions = _predict(frames, (seed[0]+dx, seed[1]+dy))
                for i, point in zip((8, 11), predictions, strict=True):
                    offsets[dx, dy].append(_bounds(point, labels[w, i], 0))
                    if (dx, dy) == (0, 0):
                        for r in RADII:
                            radii[r].append(_bounds(point, labels[w, i], r))
            for i, point in zip((8, 11), _predict(frames, seed, direct=True), strict=True):
                direct.append(_bounds(point, labels[w, i], 0))
            del frames, image
    return {"experiment": "Sanvic development sparse anchor sensitivity, 2026-12-10",
            "python": sys.version.split()[0], "numpy": np.__version__, "opencv": cv2.__version__,
            "windows": len(WINDOWS), "one_development_group": True, "manual_initializations": 8,
            "targets": 16, "tolerance_px": 6,
            "reference_radius_by_axis_px": {str(r): _summary(v) for r, v in radii.items()},
            "initial_offsets_px": [{"dx": dx, "dy": dy, **_summary(v)} for (dx, dy), v in offsets.items()],
            "direct_matched_guards": _summary(direct),
            "limits": "Sparse crops; labels 04 used as seeds, 08/11 used only for scoring; all visible; perturbations are hypothetical, not calibrated; not historical predictions, reserved test, physical continuity or event validation."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("annotations", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    print(json.dumps(run(args.package, args.annotations), indent=2, ensure_ascii=False))
