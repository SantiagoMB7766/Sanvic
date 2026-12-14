"""Bounded synthetic probes. No labels enter the adapter."""

from hashlib import sha256
from time import perf_counter

import numpy as np

from tools.mvp16_worker import STEP


def continuity(worker, count: int) -> list[dict]:
    """Run isolated uninterrupted and paused grants and compare every persisted field."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from time import time
    from tools.mvp16 import grant, history, journal, run, snapshot
    from tools.mvp16_media import isolated

    with isolated(count) as (_, stream):
        video = next(stream)[0]["original"]
    measurements = []
    reference = None
    for pause in (False, True):
        with TemporaryDirectory() as work:
            worker.costs.clear()
            start = perf_counter()
            with journal(Path(work)) as db:
                key = grant(db, "local", video, worker.recipe, count, time()+180)
                run(db, key, "local", worker, lambda: pause and len(worker.costs) == 1)
            with journal(Path(work)) as db:
                if pause:
                    run(db, key, "local", worker)
                parts, _ = history(db, key, "local")
                elapsed = perf_counter()-start
                if not all(parts) or len(worker.costs) != len(parts) or (
                        pause and parts != reference):
                    raise ValueError("Non-equivalent checkpoints")
                reference = parts
                view = snapshot(db, key, "local")
                measurements.append(dict(paused=pause, seconds=elapsed, fps=count/elapsed,
                                         events=len(view["events"]), frames=view["processed"],
                                         scored=sum(p["scored"] for p in parts),
                                         neural=sum(p["neural"] for p in worker.costs)))
    return measurements


def scene(kind: str, duration: int):
    texture = np.random.default_rng(42).integers(0, 256, (40, 40, 3), dtype=np.uint8)
    for i in range(96):
        x = 90 + min(20, i) - min(40, max(0, i-20))
        if kind == "speed":
            x = 90 + min(i, 20) - min(40, 4*max(0, i-30))
        image = np.full((320, 180, 3), (64, 43, 26), np.uint8)
        gone = kind == "gone" and i >= 32
        if not gone:
            image[160:200, x-20:x+20] = texture
        if kind == "similar" and i >= 32:
            image[160:200, 125:165] = texture
        if kind != "control" and 32 <= i < 32+duration:
            image[160:200, x-20:x+(0 if kind == "partial" else 20)] = (160, 122, 80)
        if kind == "light" and i >= 32:
            image = (image * .7).astype(np.uint8)
        yield image, None if gone else x


def occlusions(worker):
    for kind, duration in (("control", 0), ("partial", 8), ("partial", 35),
                           ("full", 1), ("full", 8), ("full", 35),
                           ("similar", 8), ("light", 8), ("speed", 8), ("gone", 64)):
        truth = []

        def frames():
            for i, (image, x) in enumerate(scene(kind, duration)):
                truth.append(x)
                yield i, i*STEP, image, "covered" if i else "start"

        rows = worker.adapter.infer(worker.model, worker.params, frames(), (90, 200),
                                    96*STEP, dict(flow=0., head=0., neural=0.))
        rows[-2].update(rows.pop())
        from tools.studio_local import witnessed
        witnessed(rows, 96)
        lost = wrong = false = 0
        recovered = None
        for i, (row, x) in enumerate(zip(rows, truth, strict=True)):
            box = row["track"]["box"]
            if box is None:
                lost += 1
            elif x is None or not (x-20 <= (box[0]+box[2])/4-70 < x+20):
                wrong += 1
            elif lost and i >= 32+duration and recovered is None:
                recovered = i-32-duration
            false += bool(row.get("result") and row["result"].get("end_ns"))
        yield kind, duration, lost, recovered, wrong, sum("scores" in r for r in rows), false


def compare(model, device: str):
    """Dedicated disposable extractor; never pass the MPS instance to CPU V4."""
    torch = model._torch
    net = model._model.to(device)
    with torch.inference_mode():
        for rep in range(3):
            durations, vectors = [], []
            for image, _ in scene("speed", 8):
                start = perf_counter()
                pixels = torch.from_numpy(model._prepare(image)).to(device)
                token = net(pixel_values=pixels).last_hidden_state[0, 0].cpu().numpy()
                vector = token.astype(np.float64)
                vectors.append(vector / np.linalg.norm(vector))
                durations.append(perf_counter()-start)
            yield np.array(vectors), len(vectors)/sum(durations), np.percentile(durations, [50, 95])*1000


class ExactCache:
    """Per-experiment bounded memoization for fixed-size, identical BGR only."""

    def __init__(self, model):
        self.model = model
        self.cache = {}

    def extract(self, image):
        if image.shape != (320, 180, 3) or image.dtype != np.uint8:
            raise ValueError("Unexpected drawing")
        key = sha256(image).digest()
        if key not in self.cache:
            if len(self.cache) >= 64:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = self.model.extract(image)
        return self.cache[key].copy()
