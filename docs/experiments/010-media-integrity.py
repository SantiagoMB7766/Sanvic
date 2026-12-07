"""Reproduce the synthetic byte-verification cost study; no video or models.

Run with the installed Sanvic Python and a NEW --output-dir under reports/.
The read-all reference replaces only the checksum routine in fresh workers;
all manifest, path, budget, identity and file-stability checks remain the same.
It is an experimental reference, not a previous production implementation.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

from sanvic import corpus_media
from sanvic.object_dataset import new_output
from sanvic.resources import peak_rss_bytes

SIZE = 64 * 1024**2
MODES = ("read_all_reference", "bounded")


def reference_hash(handle, limit, buffer):
    payload = handle.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Byte budget exceeded")
    return len(payload), hashlib.sha256(payload).hexdigest()


def worker(directory, mode):
    manifest = (directory / "manifest.jsonl").read_bytes()
    index = (directory / "media-index.jsonl").read_bytes()
    original = corpus_media._hash_stream
    if mode == "read_all_reference":
        corpus_media._hash_stream = reference_hash
    cpu, wall = time.process_time(), time.perf_counter()
    try:
        result = corpus_media.verify_media(
            io.BytesIO(manifest), io.BytesIO(index), directory,
            max_file_bytes=SIZE, max_total_bytes=SIZE,
        )
    finally:
        corpus_media._hash_stream = original
    return {
        "mode": mode, "cpu_seconds": time.process_time() - cpu,
        "wall_seconds": time.perf_counter() - wall,
        "peak_rss_bytes": peak_rss_bytes(), "verification": result,
    }


def run(directory):
    directory.mkdir()
    pattern = (b"sanvic-synthetic-byte-fixture-" * 40000)[:1024**2]
    digest = hashlib.sha256()
    with (directory / "fixture.bin").open("xb") as handle:
        for _ in range(SIZE // len(pattern)):
            handle.write(pattern)
            digest.update(pattern)
    rows = [
        {"kind": "corpus_manifest", "schema_version": 1},
        {"kind": "session", "session_id": "fixture", "group_id": "synthetic",
         "partition": "test", "frame_count": 1, "video_sha256": digest.hexdigest()},
        {"kind": "end", "sessions": 1},
    ]
    index = [{"kind": "media_index", "schema_version": 1},
             {"kind": "media", "session_id": "fixture", "relative_path": "fixture.bin"},
             {"kind": "end", "sessions": 1}]
    for name, records in (("manifest.jsonl", rows), ("media-index.jsonl", index)):
        with new_output(directory / name) as handle:
            handle.write("".join(json.dumps(r) + "\n" for r in records))
    trials, expected = [], None
    for repetition in range(3):
        order = MODES if repetition % 2 == 0 else tuple(reversed(MODES))
        for mode in order:
            completed = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--worker", mode,
                 "--output-dir", str(directory.resolve())],
                check=True, capture_output=True, text=True, timeout=60,
            )
            row = json.loads(completed.stdout)
            if expected is not None and row["verification"] != expected:
                raise ValueError("Workers did not verify identical bytes/inventories")
            expected = row["verification"]
            row.update(repetition=repetition + 1, order=list(order))
            trials.append(row)
    summary = {}
    for mode in MODES:
        summary[mode] = {}
        for key in ("cpu_seconds", "wall_seconds", "peak_rss_bytes"):
            values = [r[key] for r in trials if r["mode"] == mode and r[key] is not None]
            summary[mode][key] = ({"median": statistics.median(values), "min": min(values),
                                   "max": max(values), "n": len(values)} if values else None)
    result = {
        "study": "synthetic_media_bytes_v1", "completed": True,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "machine": platform.machine(), "processor": platform.processor()},
        "fixture_bytes": SIZE, "repetitions_per_mode": 3, "warm_filesystem_cache": True,
        "scope": "whole byte verification; RSS isolated process lifetime; no video decode, inference, energy or corpus quality",
        "reference_is_previous_sanvic_version": False,
        "source_sha256": hashlib.sha256(Path(corpus_media.__file__).read_bytes()).hexdigest(),
        "runs": trials, "summary": summary,
    }
    with new_output(directory / "experiment.json") as handle:
        handle.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--worker", choices=MODES)
    args = parser.parse_args()
    result = worker(args.output_dir, args.worker) if args.worker else run(args.output_dir)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
