"""Bottle proposal recipe for human review, separate from evaluation exports."""

from collections.abc import Callable, Iterator
from dataclasses import asdict
from hashlib import sha256
import math
from pathlib import Path
import time

import cv2
import numpy as np

from sanvic import detection, nanodet
from sanvic.images import bgr_frame_size
from tools.detection_tiles import TilePlan


MODEL_SPECS = {
    "YOLOX-S": (detection, detection.YoloXDetector, 0.17),
    "NanoDet": (nanodet, nanodet.NanoDetDetector, 0.24),
}
CLASS = 39
MAX_PIXELS = 20_000_000
TILE_BUDGET = 8
AGREEMENT = 0.72
CENTER_LIMIT = 0.16


def recipe() -> dict:
    """Uncalibrated thresholds per model, fixed before opening the first frame."""
    if detection.COCO_LABELS[CLASS] != "bottle":
        raise ValueError("Unexpected class map")
    models = {}
    for name, (module, _, score) in MODEL_SPECS.items():
        models[name] = {
            "id": module.MODEL_ID, "sha256": module.MODEL_SHA256,
            "size": module.MODEL_SIZE_BYTES, "input": module.INPUT_SIZE,
            "settings": asdict(detection.DetectionSettings(score, 0.55)),
            "preprocess": (
                {"color": "RGB", "range": [0, 255], "pad": "top_left_114", "resize": "linear"}
                if module is detection else
                {"color": "RGB", "mean": list(nanodet.MEAN), "std": list(nanodet.STD),
                 "pad": "center_black", "resize": "area"}
            ),
        }
    return {
        "version": "bottle-proposals-v1", "class_id": CLASS, "label": "bottle",
        "backend": "opencv_cpu", "opencv": cv2.__version__, "numpy": np.__version__,
        "tile_budget": TILE_BUDGET, "extent_hw": [384, 160],
        "merge_iou": AGREEMENT, "max_center_offset": CENTER_LIMIT,
        "models": models, "calibrated": False,
    }


def crops(height: int, width: int) -> Iterator[tuple[int, int, int, int]]:
    """Always include context; use #517 for larger frames when feasible."""
    yield 0, 0, width, height
    if max(height, width) <= 640:
        return
    try:
        plan = TilePlan((height, width), (384, 160), TILE_BUDGET)
    except ValueError:
        # A narrow or panoramic frame can be infeasible. Record global only.
        return
    for tile in plan.tiles:
        if tile.side != width or tile.side != height:
            yield tile.x, tile.y, tile.x + tile.side, tile.y + tile.side


def _transform(model: str, rect: tuple[int, int, int, int]) -> dict:
    x, y, r, b = rect
    w, h = r - x, b - y
    side = MODEL_SPECS[model][0].INPUT_SIZE
    if model == "YOLOX-S":
        scale = min(side / w, side / h)
        rw, rh = max(1, int(w * scale)), max(1, int(h * scale))
        left, top = 0, 0
    else:
        rw = max(1, w * side // max(w, h))
        rh = max(1, h * side // max(w, h))
        left, top = (side - rw) // 2, (side - rh) // 2
    return {"crop": list(rect), "input": side, "resized": [rw, rh], "pad_xy": [left, top]}


def _map(item: detection.Detection, rect: tuple[int, int, int, int],
         width: int, height: int) -> dict:
    x, y, r, b = rect
    l1, t1, r1, b1 = item.box_xyxy
    if (item.class_id != CLASS or item.label != "bottle" or not 0 <= item.score <= 1
            or not 0 <= l1 < r1 <= r - x or not 0 <= t1 < b1 <= b - y):
        raise ValueError("Invalid bottle detection")
    # Both adapters have already inverted padding and integer resizing.
    raw = [x + l1, y + t1, x + r1, y + b1]
    box = [math.floor(raw[0]), math.floor(raw[1]), math.ceil(raw[2]), math.ceil(raw[3])]
    if not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height):
        raise ValueError("Box outside original grid")
    seam = ((x > 0 and l1 < 2) or (y > 0 and t1 < 2)
            or (r < width and r - x - r1 < 2) or (b < height and b - y - b1 < 2))
    return {"score": item.score, "box": box, "raw": raw, "local": list(item.box_xyxy),
            "seam": seam, "class_id": CLASS}


def overlap(a: list[int], b: list[int]) -> tuple[float, float]:
    """IoU and largest center displacement in units of the smaller side per axis."""
    w, h = a[2] - a[0], a[3] - a[1]
    u, v = b[2] - b[0], b[3] - b[1]
    dx = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    dy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    iou = dx * dy / (w * h + u * v - dx * dy)
    delta = max(abs(a[0]+a[2]-b[0]-b[2]) / (2*min(w, u)),
                abs(a[1]+a[3]-b[1]-b[3]) / (2*min(h, v)))
    return iou, delta


def group_proposals(raw: list[dict]) -> list[dict]:
    """Attach alternatives to an actual detection. Avoid transitive chains.

    Rank by interior before seam, then model preference, then that model's
    score. Never let a representative absorb two instances from the same
    pass. Overlaps that do not meet the strict rule stay directly editable.
    """
    ranked = sorted(raw, key=lambda a: (a["seam"], a["model"] != "YOLOX-S", -a["score"]))
    groups: list[dict] = []
    for p in ranked:
        matches = []
        suspect = p["seam"]
        for g in groups:
            iou, delta = overlap(g["box"], p["box"])
            if iou < 0.35:
                continue
            same_pass = any(entry["pass"] == p["pass"] for entry in [g, *g["duplicates"]])
            if iou >= AGREEMENT and delta <= CENTER_LIMIT and not same_pass:
                matches.append(g)
            else:
                g["suspect"] = suspect = True
        if len(matches) == 1:
            matches[0]["duplicates"].append(p)
        else:
            for candidate in matches:
                candidate["suspect"] = True
            groups.append({**p, "suspect": suspect or bool(matches), "duplicates": []})
    return sorted(groups, key=lambda g: (g["box"][1], g["box"][0], g["id"]))


class Engine:
    """One bounded frame at a time; the owner serializes calls and checks access."""

    def __init__(self, models: dict[str, Path], gate: Callable[[], None]) -> None:
        if set(models) != set(MODEL_SPECS):
            raise ValueError("Missing or unexpected detector")
        self.detectors: dict[str, detection.ObjectDetector] = {}
        self.gate = gate
        for name, (_, factory, score) in MODEL_SPECS.items():
            gate()
            self.detectors[name] = factory(models[name], detection.DetectionSettings(score, 0.55))
            gate()

    def predict(self, frame: np.ndarray, pixels_sha256: str) -> dict:
        self.gate()
        start, cpu = time.perf_counter(), time.process_time()
        h, w = bgr_frame_size(frame)
        if (w*h > MAX_PIXELS or max(w, h) > 8192 or not frame.flags.c_contiguous
                or sha256(frame).hexdigest() != pixels_sha256):
            raise ValueError("Incompatible native pixels")
        passes: list[dict] = []
        raw: list[dict] = []
        for name, net in self.detectors.items():
            for index, rect in enumerate(crops(h, w)):
                self.gate()
                x, y, r, b = rect
                method = f"Recorte {index}" if index else "Global"
                t = time.perf_counter()
                rows = net.detect(frame[y:b, x:r])
                duration = time.perf_counter() - t
                self.gate()
                n = len(raw)
                for item in rows:
                    if item.class_id == CLASS:
                        raw.append({
                            **_map(item, rect, w, h), "model": name, "pass": len(passes),
                            "method": method, "id": f"p-{pixels_sha256[:16]}-{len(raw)+1:03}",
                        })
                passes.append({
                    **_transform(name, rect), "model": name, "method": method,
                    "ms": round(duration*1000, 3), "count": len(raw)-n,
                })
        groups = group_proposals(raw)
        self.gate()
        return {"pixels": pixels_sha256, "passes": passes, "predictions": groups,
                "ms": round((time.perf_counter()-start)*1000, 3),
                "cpu_ms": round((time.process_time()-cpu)*1000, 3)}
