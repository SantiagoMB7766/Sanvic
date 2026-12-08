"""Compare previous identity-copy preprocessing and elision on identical inputs."""
import json
import platform
import statistics
import time

import cv2
import numpy as np

from sanvic.engine import Engine, Settings


def main():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    rng = np.random.default_rng(42)
    rows = []
    for shape in ((64, 128, 3), (320, 320, 3)):
        frames = [rng.integers(0, 256, shape, np.uint8) for _ in range(30)]
        times = {"copy": [], "elide": []}
        for rep in range(7):
            results = {}
            for mode in (("copy", "elide") if rep % 2 == 0 else ("elide", "copy")):
                engine = Engine(Settings(compensate_illumination=True))
                start = time.process_time_ns()
                observations = []
                for i, frame in enumerate(frames):
                    if mode == "copy":
                        frame = cv2.resize(frame, (shape[1], shape[0]),
                                           interpolation=cv2.INTER_AREA)
                    observations.append(engine.process(frame, i / 25))
                times[mode].append((time.process_time_ns() - start) / 30 / 1e6)
                results[mode] = (observations, engine.stats(), tuple(engine.buffer._items))
            assert results["copy"] == results["elide"]
        rows.append({"shape": shape, "cpu_ms": times,
                     "median_cpu_ms": {k: statistics.median(v) for k, v in times.items()},
                     "equal": True, "copy_payload_bytes_per_frame": int(np.prod(shape))})
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "opencv": cv2.__version__, "numpy": np.__version__, "threads": 1,
                      "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
