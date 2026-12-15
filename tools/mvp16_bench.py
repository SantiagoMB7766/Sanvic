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
                    run(db, key, "local", worker, resume_revision=0)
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
    other = np.random.default_rng(43).integers(0, 256, (40, 40, 3), dtype=np.uint8)
    for i in range(96):
        x = 90 + min(20, i) - min(40, max(0, i-20))
        if kind == "speed":
            x = 90 + min(i, 20) - min(40, 4*max(0, i-30))
        if kind == "rest":
            x = 90
        image = np.full((320, 180, 3), (64, 43, 26), np.uint8)
        gone = kind == "gone" and i >= 32
        if not gone:
            image[160:200, x-20:x+20] = texture
        if kind == "similar" and i >= 32:
            image[160:200, 125:165] = texture
        if kind == "symmetric" and i >= 32+duration:
            # Mirror around x=115; disjoint from the target throughout reappearance.
            mirror = 230-x
            image[160:200, mirror-20:mirror+20] = texture
        if kind in ("crossing", "distinct") and i >= 32:
            # The second object passes in front; appearance is not an identity.
            second = max(25, 155-3*(i-32))
            image[160:200, second-20:second+20] = texture if kind == "crossing" else other
        if kind not in ("control", "rest") and 32 <= i < 32+duration:
            image[160:200, x-20:x+(0 if kind == "partial" else 20)] = (160, 122, 80)
        if kind == "light" and i >= 32:
            image = (image * .7).astype(np.uint8)
        yield image, None if gone else x


def joint_interval(steps: int, acceleration: int, delta_v: int) -> tuple[int, int] | None:
    """Integer residual position at fixed final velocity; #280 comment 7732339677."""
    if any(type(x) is not int for x in (steps, acceleration, delta_v)) or min(steps, acceleration) < 0:
        raise ValueError("Expected integer motion and a nonnegative horizon and bound")
    if abs(delta_v) > acceleration * steps:
        return None
    if not acceleration or not steps:
        return 0, 0
    # Shift controls by +a. Pack the resulting mass onto the smallest/largest
    # integer weights respectively, leaving at most one partially filled weight.
    q, r = divmod(delta_v + acceleration * steps, 2 * acceleration)
    margin = acceleration * steps * (steps + 1) // 2
    lower = -margin + acceleration * q * (q+1) + r * (q+1)
    upper = -margin + acceleration * q * (2*steps-q+1) + r * (steps-q)
    return lower, upper


def hypotheses(x0: int, v0: int, steps: int, acceleration: int,
               candidates: list[tuple[int, int]]) -> dict:
    """Reject impossible pairs only. A compatible visible copy is not an identity."""
    if type(x0) is not int or type(v0) is not int:
        raise ValueError("Integer origin required")
    joint_interval(steps, acceleration, 0)
    plausible = []
    for x, v in candidates:
        if type(x) is not int or type(v) is not int:
            raise ValueError("Integer pair required")
        bounds = joint_interval(steps, acceleration, v-v0)
        if bounds and bounds[0] <= x-x0-steps*v0 <= bounds[1]:
            plausible.append((x, v))
    return dict(visible=plausible, alternatives=("hidden", "substitution"),
                association=None, require_new_block=True)


def reacquisition(worker, kind: str, duration: int, *, seam: int = 96) -> dict:
    """Offline counterfactual for exact generated texture, not an adapter change."""
    from tools.studio_local import witnessed

    sequence = list(scene(kind, duration))
    template = sequence[0][0][160:200, 70:110].copy()

    def unique(image):
        # Exhaustive scan on the generated horizontal rail. Never use target x.
        matches = [x for x in range(20, 161)
                   if np.array_equal(image[160:200, x-20:x+20], template)]
        return matches[0] if len(matches) == 1 else None

    def block(start, end, seed):
        frames = ((i-start, (i-start)*STEP, sequence[i][0], "covered" if i > start else "start")
                  for i in range(start, end))
        rows = worker.adapter.infer(worker.model, worker.params, frames, (seed, 200),
                                    (end-start)*STEP, dict(flow=0., head=0., neural=0.))
        rows[-2].update(rows.pop())
        witnessed(rows, end-start)
        return rows

    def measure(rows):
        ious, missing, wrong, scored, false = [], 0, 0, 0, 0
        ambiguous = warmup = absent = uncovered = 0
        first = None
        for i, row in enumerate(rows):
            x = sequence[i][1]
            rect = row["track"]["box"] if row else None
            if row:
                scored += int("scores" in row)
                ambiguous += row["decision"] == "ambiguous"
                warmup += row["decision"] == "warmup"
                absent += row["decision"] == "absent"
                false += bool(row.get("result") and row["result"].get("end_ns"))
            else:
                uncovered += 1
            if not rect:
                missing += 1
                continue
            if x is None:
                wrong += 1
                continue
            l, t, r, b = [v/2 for v in rect]
            l, r = l-70, r-70
            intersection = max(0, min(r, x+12)-max(l, x-12))*max(0, min(b, 200)-max(t, 176))
            ious.append(intersection/(24**2+(r-l)*(b-t)-intersection))
            if not intersection:
                wrong += 1
            elif first is None and i >= 32+duration:
                first = i-32-duration
        return dict(missing=missing, wrong=wrong, scored=scored, false=false,
                    frames=len(rows), located=len(rows)-missing, ambiguous=ambiguous,
                    warmup=warmup, absent=absent, uncovered=uncovered,
                    delay=first, meanIou=float(np.mean(ious)) if ious else None)

    if not 32 < seam <= 96:
        raise ValueError("Invalid generated seam")
    base = block(0, seam, 90) + [None]*(96-seam)
    updated = base.copy()
    starts = []
    for i, row in enumerate(updated):
        if row and row["track"]["box"]:
            continue
        seed = unique(sequence[i][0])
        if seed is None:
            continue
        # A new observation starts from scratch. Never extend the prior episode.
        end = seam if i < seam else 96
        updated[i:end] = block(i, end, seed)
        starts.append(i)
    return dict(kind=kind, duration=duration, seam=seam, visible=.5 if kind == "partial" else 0.,
                starts=starts, baseline=measure(base), candidate=measure(updated))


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
