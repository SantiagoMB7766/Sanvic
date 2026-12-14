"""Drawing-only child process. The optional local adapter is supplied by its owner."""

from hashlib import sha256
import json
from pathlib import Path
import resource
import sys
from time import perf_counter, process_time

import cv2
import numpy as np

from tools.recognition_lab import _set_opencv
from tools.studio_local import jpeg, prepared, profile_id, region


def run(adapter, checkpoint: Path, work: Path, bases: list[str], digest: str) -> dict:
    import av

    _set_opencv()
    start, cpu = perf_counter(), process_time()
    params = adapter.weights()
    model = adapter.lab.DinoV2Embedding(checkpoint, letterbox=True)
    load = perf_counter() - start
    identity = sha256(b"generated-flowbase-cpu-r1" + Path(adapter.__file__).read_bytes()
                      + Path(adapter.__file__).with_name("head-flowbase_strict.npz").read_bytes()).hexdigest()
    times = dict(flow=0., head=0., neural=0., encoding=0.)
    rows = []
    sources = []
    count = {1: 50, 2: 265}[len(bases)]
    for (path, mapping), base in zip(prepared(work, count, digest=digest), bases, strict=True):
        pictures = []
        origin = int(mapping["pts"][0])
        sources.append([mapping["original"], mapping["sha256"]])

        def frames():
            with av.open(str(path)) as media:
                for i, (frame, pts) in enumerate(zip(media.decode(video=0), mapping["pts"], strict=True)):
                    local = round(frame.pts * frame.time_base * 10**9)
                    if origin + local != int(pts):
                        raise ValueError("Invalid source clock")
                    pixels = np.ascontiguousarray(frame.to_ndarray(format="bgr24"))
                    tick = perf_counter()
                    pictures.append(jpeg(cv2.copyMakeBorder(pixels, 0, 0, 70, 70, cv2.BORDER_CONSTANT)))
                    times["encoding"] += perf_counter() - tick
                    yield i, local, pixels, "covered" if i else "start"

        part = adapter.infer(model, params, frames(), region(base), int(mapping["duration"]), times)
        part[-2].update(part.pop())
        for row, picture in zip(part, pictures, strict=True):
            row.update(jpeg=picture, boxes=[])
        rows.extend(part)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(rows=rows, sources=sources, model=identity, profile=profile_id(";".join(bases), sources),
                cpu=process_time()-cpu, load=load, stages=times, encoding=times["encoding"],
                inference=times["flow"]+times["head"]+times["neural"],
                peak_bytes=rss if sys.platform == "darwin" else rss*1024)


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])
    import visual_adapter as adapter

    print(json.dumps(run(adapter, Path(sys.argv[3]), Path(sys.argv[2]), sys.stdin.readline().strip().split(";"), sys.argv[4]),
                     allow_nan=False))
