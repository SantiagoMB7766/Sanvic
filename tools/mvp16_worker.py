"""Serial CPU V4 on generated drawings. No HTTP, path selection or model download."""

from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter

from tools import studio_local
from tools.dinov2_lab import DinoV2Embedding, MODEL_SHA256
from tools.mvp16 import fingerprint

STEP = 40_000_000


def validate_track(box) -> None:
    # Adapter coordinates: 180 x 320, padded by 70 columns per side, then doubled.
    if (not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box)
            or not 140 <= box[0] < box[2] <= 500 or not 0 <= box[1] < box[3] <= 640):
        raise ValueError("Invalid generated track geometry")


class Worker:
    def __init__(self, weights: Path, adapter: Path, expected: str):
        if studio_local.model_identity(adapter) != expected or "av" in sys.modules:
            raise ValueError("Invalid worker environment")
        sys.path.insert(0, str(adapter.parent))
        try:
            import visual_adapter
        finally:
            sys.path.pop(0)
        if not adapter.samefile(visual_adapter.__file__):
            raise ValueError("Wrong adapter")
        self.adapter = visual_adapter
        self.params = visual_adapter.weights()
        self.model = DinoV2Embedding(weights, letterbox=True)
        self.costs = []
        source = Path(__file__).resolve().parents[1]
        self.recipe = fingerprint(["generated-cpu-r1", MODEL_SHA256, expected, *[
            sha256(p.read_bytes()).hexdigest() for p in [
                adapter.parent / "fuente/motion.py", Path(__file__),
                *(source / f"tools/{name}.py" for name in
                  ("studio_local", "dinov2_lab", "action_dino_lab", "mvp16_media")),
                *(source / f"sanvic/{name}.py" for name in
                  ("offline_association", "offline_object_recognition", "temporal"))]]])

    def segment(self, mapping, frames, authorize):
        first = mapping["first"]
        size = len(mapping["pts"])
        clocks, images = [], []
        costs = dict(flow=0., head=0., neural=0.)
        start = perf_counter()

        def observations():
            for i, (clock, pixels) in enumerate(frames):
                authorize()
                clocks.append(list(clock))
                images.append(pixels)
                yield i, int(mapping["pts"][i])-int(mapping["pts"][0]), pixels, "covered" if i else "start"

        # Same initial base as the existing studio_import tabletop profile.
        seed = (90, 200) if "profile" in mapping else (90, 200 - 2*min(first % 50, 50-first % 50))
        rows = self.adapter.infer(self.model, self.params, observations(), seed, size*STEP, costs)
        if len(images) != size or len(rows) != size+1 or "av" in sys.modules:
            raise ValueError("Incomplete or mixed worker")
        rows[-2].update(rows.pop())
        studio_local.witnessed(rows, size)
        events = []
        for i, row in enumerate(rows):
            box = row["track"]["box"]
            if box is not None:
                validate_track(box)
            if (box is None) != (row["decision"] == "absent"):
                raise ValueError("Inconsistent lost track")
            result = row.get("result")
            if result and result.get("end_ns"):
                action = result["run"]["action"]
                j, remainder = divmod(int(action["confirmation"]["timestamp_ns"]), STEP)
                if remainder or not 0 <= j <= i or rows[j]["track"]["box"] is None:
                    raise ValueError("Invalid confirmation")
                picture = studio_local.jpeg(images[j])
                start_index = action["first"]["frame_index"]
                if not 0 <= start_index <= j or int(action["first"]["timestamp_ns"]) != start_index*STEP:
                    raise ValueError("Invalid generated action start")
                events.append(dict(action=("lift", "place")[action["label"]], frame=first+j,
                                   first=first+start_index,
                                   end=first+i, image=picture, imageDigest=sha256(picture.encode()).hexdigest(),
                                   confirmationNs=mapping["pts"][j],
                                   track=rows[j]["track"]["box"],
                                   trail=[r["track"]["box"] for r in rows[max(0, j-12):j+1]]))
        self.costs.append(dict(costs, total=perf_counter()-start))
        return dict(map=mapping, clocks=clocks, events=events, seed=list(seed),
                    timeline=[{k: row[k] for k in ("block", "decision", "scores", "track", "boundary")
                               if k in row} for row in rows],
                    observationDigest=fingerprint(rows), scored=sum("scores" in r for r in rows),
                    lost=sum(r["decision"] == "absent" for r in rows),
                    nextState="reset-window-producer-tracker", eof=rows[-1]["eof"])
