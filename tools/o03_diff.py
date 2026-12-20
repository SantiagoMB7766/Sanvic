"""Reconcile one generated cycle with a historical block, then compare stages."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from sanvic import detection
from tools.o03_audit import MODEL, _iou, _require


def _raw(path, row):
    with path.open("rb") as stream:
        raw = np.load(stream, allow_pickle=False)
        _require(not stream.read(1) and raw.dtype == np.float32 and raw.shape == (1, 8400, 85)
                 and sha256(raw.tobytes()).hexdigest() == row["raw"] and np.isfinite(raw).all(), "tensor")
    return raw


def _load(root, pin):
    report = json.loads((root / "probe.json").read_bytes())
    model, env = report["model"], report["environment"]
    _require(model["model_sha256"] == MODEL and model["backend"] == "opencv_cpu"
             and model["settings"] == asdict(detection.DetectionSettings())
             and env["threads"] == 1 and env["opencl"] is False
             and (env["opencv"], env["numpy"]) == ("4.14.0", "2.5.5"), "model/profile")
    cycle = b"".join(json.dumps(f["detections"], allow_nan=False, sort_keys=True).encode() + b"\n"
                     for f in report["frames"])
    _require(len(report["frames"]) == 3 and
             sha256(cycle * 20).hexdigest() == report["output_sha256"] == pin, "historical block")
    return report["frames"]


def _ordered(a):
    # Monotone FP32 indices, coalescing signed zero.
    i = a.view(np.int32).astype(np.int64)
    return np.where(i < 0, -(1 << 31) - i, i)


def _distribution(values):
    return {f"p{q}": float(np.percentile(values, q, method="higher")) for q in (50, 95, 99, 100)}


def _rank(raw):
    classes = raw[0, :, 5:].argmax(axis=1)
    score = raw[0, :, 4] * raw[0, np.arange(8400), 5 + classes]
    return classes, score, np.flatnonzero(score >= np.float32(.4))


def _geometry(a, b):
    return dict(max_px=max(abs(p-q) for p, q in zip(a, b, strict=True)), iou=_iou(a, b))


def _replay(raw, frame):
    # Re-decode both original tensors in this one process. Do not re-run the network.
    items = detection.decode_output(raw, tuple(frame["size"]), tuple(frame["scales"]),
                                    detection.DetectionSettings())
    rows = json.loads(json.dumps([asdict(d) for d in items]))
    return rows == frame["detections"]


def contrast(a: Path, b: Path, pin_a: str, pin_b: str) -> list[dict]:
    """Report unrounded differences, including decisions either side of the gates."""
    out = []
    for i, (x, y) in enumerate(zip(_load(a, pin_a), _load(b, pin_b), strict=True)):
        for field in ("bgr", "image_shape", "image_type", "blob", "shape", "dtype", "size", "scales"):
            _require(x[field] == y[field], f"{i}.{field}")
        u, v = _raw(a / f"{i}.npy", x), _raw(b / f"{i}.npy", y)
        error = np.abs(u.astype(float) - v)
        # Exclude near-zero denominators: relative error there is uninformative.
        mask = np.abs(u) >= 1e-3
        rel = error[mask] / np.abs(u[mask])
        ulp = np.abs(_ordered(u) - _ordered(v))
        c, s, p = _rank(u)
        d, t, q = _rank(v)
        common = np.intersect1d(p, q)
        slacks = [abs(_iou(row["boxes"][j], box) - .5)
                  for row in (x, y) for j in row["kept"] for k, box in enumerate(row["boxes"])
                  if k > j and row["classes"][j] == row["classes"][k]]
        pairs = []
        for first, second in zip(x["detections"], y["detections"]):
            scores = np.asarray([first["score"], second["score"]], dtype=np.float32)
            pairs.append(dict(same_class=first["class_id"] == second["class_id"],
                              score=abs(first["score"] - second["score"]),
                              score_ulp=int(abs(np.diff(_ordered(scores))[0])),
                              **_geometry(first["box_xyxy"], second["box_xyxy"])))
        ranked = [j[np.argsort(-z[j], kind="stable")].tolist() for j, z in ((p, s), (q, t))]
        out.append(dict(index=i, raw_cells=u.size, different=int(np.count_nonzero(error)),
                        absolute=_distribution(error), relative=_distribution(rel), relative_n=rel.size,
                        ulp=_distribution(ulp), replays=[_replay(u, x), _replay(v, y)],
                        confidence_flips=int(np.setxor1d(p, q).size),
                        nearest_score=float(min(np.min(abs(z-.4)) for z in (s, t))),
                        class_flips=int(np.count_nonzero(c[common] != d[common])),
                        inactive_class_flips=int(np.count_nonzero((c != d) & (s < .4) & (t < .4))),
                        ranks_equal=ranked[0] == ranked[1], candidates=[len(p), len(q)],
                        max_candidate_score=float(np.max(abs(s[common]-t[common]), initial=0)),
                        nms_equal=x["kept"] == y["kept"], nearest_nms=min(slacks, default=None),
                        count_change=len(y["detections"]) - len(x["detections"]), pairs=pairs))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("first_pin")
    parser.add_argument("second_pin")
    args = parser.parse_args()
    print(json.dumps(contrast(args.first, args.second, args.first_pin, args.second_pin), allow_nan=False))
