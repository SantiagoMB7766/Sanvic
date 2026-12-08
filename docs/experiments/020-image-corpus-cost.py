"""Measure the new image preparation tool in fresh, alternating processes.

The baseline is this delivery's initial draft, before releasing image buffers
between iterations. It is not a feature from a previous Sanvic release.
No images, paths or corpus fingerprints appear in the final report.
"""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import time
import types

from sanvic import prepare_image_corpus as candidate
from sanvic.resources import peak_rss_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--media-index", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker", choices=("baseline", "buffers", "candidate"))
    args = parser.parse_args()
    if args.worker:
        candidate.cv2.setNumThreads(1 if args.worker == "candidate" else 9)
        prepare = candidate.prepare_images
        if args.worker == "baseline":
            source = Path(candidate.__file__).read_text()
            release = "                del payload, image, encoded\n"
            if source.count(release) != 1:
                raise ValueError("Cannot reconstruct the initial draft")
            module = types.ModuleType("sanvic._image_corpus_baseline")
            exec(compile(source.replace(release, ""), "initial-draft", "exec"), module.__dict__)
            prepare = module.prepare_images
        cpu, wall = time.process_time(), time.perf_counter()
        with args.manifest.open("rb") as manifest, args.media_index.open("rb") as index:
            report = prepare(manifest, index, args.source_root, args.output)
        result = {"cpu_seconds": time.process_time() - cpu,
                  "wall_seconds": time.perf_counter() - wall,
                  "peak_rss_bytes": peak_rss_bytes(), "images": report["images"],
                  "source_bytes": report["source_bytes"], "png_bytes": report["png_bytes"],
                  "opencv_threads": candidate.cv2.getNumThreads()}
        result["fingerprints"] = {
            str(p.relative_to(args.output)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(args.output.rglob("*"))
            if p.is_file() and p.name != "preparation.json"
        }
        print(json.dumps(result, allow_nan=False))
        return
    args.output.mkdir(exist_ok=False)
    runs = {"baseline": [], "buffers": [], "candidate": []}
    identical = True
    for repetition in range(3):
        order = list(runs)
        order = order[repetition:] + order[:repetition]
        fingerprints = []
        for variant in order:
            output = args.output / f"{repetition}-{variant}"
            command = [sys.executable, __file__, "--worker", variant,
                       "--manifest", str(args.manifest), "--media-index", str(args.media_index),
                       "--source-root", str(args.source_root), "--output", str(output)]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=180, check=True)
            result = json.loads(completed.stdout)
            fingerprints.append(result.pop("fingerprints"))
            runs[variant].append(result)
            shutil.rmtree(output)
        identical &= all(value == fingerprints[0] for value in fingerprints[1:])
    cpuinfo = Path("/proc/cpuinfo")
    cpu = next((line.split(":", 1)[1].strip() for line in cpuinfo.read_text().splitlines()
                if line.startswith("model name")), "unknown") if cpuinfo.is_file() else "unknown"
    print(json.dumps({
        "scope": "new_preparation_draft_buffers_and_cli_threads_not_neural_accuracy",
        "python": platform.python_version(), "platform": platform.system(),
        "machine": platform.machine(), "cpu": cpu, "repetitions": 3,
        "candidate_source_sha256": hashlib.sha256(Path(candidate.__file__).read_bytes()).hexdigest(),
        "rotated_order": True,
        "prepared_files_identical": identical, "runs": runs,
        "medians": {name: {metric: statistics.median(r[metric] for r in results)
                           for metric in ("cpu_seconds", "wall_seconds", "peak_rss_bytes")}
                    for name, results in runs.items()},
        "limitations": ["not_energy", "not_hardware_of_client", "not_neural_accuracy",
                        "peak_rss_includes_imports", "native_decoder_memory_not_bounded_by_pixel_check"],
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
