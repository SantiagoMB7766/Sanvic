"""Isolated optional CPU inference on the pinned generated symbols only."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter, process_time

from tools import action_dino_lab as lab
from tools.dino_supervised_lab import _identity
from tools.recognition_lab import _set_opencv
from tools.studio_engine import MANIFEST, fixture, pinned


def verify(root: Path, weights: Path) -> dict:
    _set_opencv()
    _, expected = fixture(root)
    clips = pinned(root / "batch/clips.json", MANIFEST)
    lab.validate(clips)
    profile = {k: str(v) if k.endswith("_ns") else v for k, v in asdict(lab.PROFILE).items()}
    metadata = dict(backbone=_identity(), manifest=MANIFEST, profile=profile,
                    code=sha256(Path(lab.__file__).read_bytes()).hexdigest())
    pinned(root / "generated/sha256.json", "6925293d8d508f827de30b3a04b2a4cfafe1dcb420cc32b8b5dff77ec52dfe6e")
    head, _ = lab._reload(root / "generated", metadata)
    before, cpu = perf_counter(), process_time()
    model = lab.DinoV2Embedding(weights, letterbox=True)
    start = perf_counter()
    clip = next(c for c in clips if c["clip"] == "c3")
    rows = lab.predict(clip, lambda f: model.extract(lab._pixels(root / "batch", f)), head)
    elapsed = perf_counter() - start
    if json.dumps(rows, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Generated predictions diverged")
    return dict(rows=rows, load=start-before, inference=elapsed, cpu=process_time()-cpu)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2])), allow_nan=False))
