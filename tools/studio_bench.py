"""Local generated c3 benchmark. One fresh interpreter per device, no model changes."""

import argparse
import json
from pathlib import Path
import resource
from time import perf_counter

import numpy as np

from tools import action_dino_lab as lab
from tools.recognition_lab import _set_opencv
from tools.studio_engine import BLIND, MANIFEST, pinned


def measure(root: Path, weights: Path, device: str) -> None:
    _set_opencv()
    blind = pinned(root / "generated/blind.json", BLIND)
    expected = blind["predictions"]["c3"]
    clip = next(c for c in pinned(root / "batch/clips.json", MANIFEST) if c["clip"] == "c3")
    head = np.asarray(pinned(root / "generated/head.json", blind["model"])["head"])
    before = perf_counter()
    encoder = lab.DinoV2Embedding(weights, letterbox=True)
    torch = encoder._torch
    synchronize = torch.mps.synchronize if device == "mps" else lambda: None
    model = encoder._model.to(device)
    synchronize()
    loaded = perf_counter()
    samples = []

    def extract(frame):
        image = lab._pixels(root / "batch", frame)
        start = perf_counter()
        cpu = torch.from_numpy(encoder._prepare(image))
        prepared = perf_counter()
        tensor = cpu.to(device)
        synchronize()
        sent = perf_counter()
        with torch.inference_mode():
            cls = model(pixel_values=tensor).last_hidden_state[0, 0]
        queued = perf_counter()
        synchronize()
        finished = perf_counter()
        vector = cls.cpu().numpy().astype(np.float64)
        vector /= np.linalg.norm(vector)
        end = perf_counter()
        samples.append([end-start, sent-prepared, finished-queued, end-finished])
        return vector

    for repeat in range(4):
        samples.clear()
        start = perf_counter()
        rows = lab.predict(clip, extract, head)
        elapsed = perf_counter() - start
        scores = [np.max(np.abs(np.subtract(a["scores"], b["scores"])))
                  for a, b in zip(rows, expected, strict=True) if "scores" in a and "scores" in b]
        def decisions(row):
            return {k: v for k, v in row.items() if k != "scores"}

        changes = sum(int(np.argmax(a["scores"]) != np.argmax(b["scores"]))
                      for a, b in zip(rows, expected) if "scores" in a and "scores" in b)
        print(json.dumps(dict(device=device, torch=torch.__version__, repeat=repeat,
              load=loaded-before, first=samples[0][0], wall=elapsed, fps=len(samples)/elapsed,
              n=len(samples), ms=np.percentile(np.array(samples)*1000, [50, 95], axis=0).tolist(),
              rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              gpu=torch.mps.driver_allocated_memory() if device == "mps" else None,
              compared=len(scores), delta=max(scores, default=None),
              classes=changes if scores else None,
              changes=sum(decisions(a) != decisions(b) for a, b in zip(rows, expected)),
              exact=rows == expected), allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("device", choices=["cpu", "mps"])
    args = parser.parse_args()
    measure(args.root, args.weights, args.device)
