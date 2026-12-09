"""Reproduce the two-route, two-scene r3 matrix on a hosted Linux runner."""

import argparse
import hashlib
import io
import json
import math
import os
import resource
import subprocess
import sys
import time
import tracemalloc
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np

from concurrency_r3 import (
    MAX_EXPORT, MAX_LATE, NS, Offer, Scheduler, SupervisedWorker,
    digest, environment, infer, json_bytes, make_detector, peak_rss, proc_memory, regression_source,
    write_trace,
)
from sanvic.evaluate_objects import evaluate_streams
from sanvic.object_dataset import PredictionWriter
from sanvic.object_evaluation import Box, ObjectBox, ObjectPrediction
MIB = 1024**2
# Also independently verified byte-for-byte by the detector in the worker.
MODEL_SHA256 = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
MODEL_SIZE_BYTES = 35_858_002
SCENES = {"stop": (640, 640, 3), "rectangle": (360, 640, 3)}
CONDITIONS = {"quiet": ((0, 26, 52, 78), 1_500_000_000), "saturated": (tuple(range(100)), 40_000_000)}
PERCENTILES = (50, 95, 99)


def quantile(values, p, denominator=None):
    count = len(values) if denominator is None else denominator
    rank = (p * count + 99) // 100
    return sorted(values)[rank - 1] if 0 < rank <= len(values) else None


def measure(rows):
    published = sorted((row for row in rows if row["published"] is not None),
                       key=lambda row: row["published"])
    ages = [row["published"] - row["offered"] for row in published]
    intervals = [b["published"] - a["published"] for a, b in zip(published, published[1:])]
    cdf = {}
    for p in PERCENTILES:
        age = quantile(ages, p, len(rows))
        cdf[p] = dict(
            age_ns=age, status="not_reached" if age is None else "reached",
            F=(len(ages) if age is None else sum(value <= age for value in ages)) / len(rows),
        )
    return dict(
        coverage=len(ages) / len(rows), F=cdf,
        age={str(p): quantile(ages, p) for p in PERCENTILES} | {"max": max(ages, default=None)},
        interval={str(p): quantile(intervals, p) for p in PERCENTILES}
        | {"max": max(intervals, default=None)},
    )


def evaluate(scene, rows, directory, boxes):
    height, width, _ = SCENES[scene]
    reference = io.BytesIO()
    reference.write(json_bytes(dict(kind="manifest", schema_version=1, role="reference")) + b"\n")
    for index in range(100):
        reference.write(json_bytes(dict(
            kind="frame", session_id="regression", frame_index=index, objects=boxes,
        )) + b"\n")
    reference.write(b'{"kind":"end","records":100}\n')
    reference.seek(0)
    with (directory / "predictions.jsonl").open("x") as handle:
        writer = PredictionWriter(handle, "regression", {"model_sha256": MODEL_SHA256}, 0.4)
        for row in rows:
            if row["published"] is not None:
                writer.write(row["index"], tuple(
                    ObjectPrediction(
                        ObjectBox(cls, Box(x1 / width, y1 / height, x2 / width, y2 / height)),
                        score,
                    )
                    for cls, (x1, y1, x2, y2), score, _ in row["result"]["objects"]
                ))
        writer.finish()
    with ((directory / "predictions.jsonl").open("rb") as predicted,
          (directory / "evaluation-validation.jsonl").open("x") as report):
        summary = evaluate_streams(reference, predicted, max_boxes_per_frame=50,
                                   session_report=report, partition="validation")
    (directory / "reference.jsonl").write_bytes(reference.getvalue())
    return summary


def wait_until(target, scheduler):
    while (remaining := target - time.monotonic_ns()) > 0:
        delay = remaining / NS
        if scheduler.active is None:
            time.sleep(delay)
        else:
            scheduler.collect(delay)


def replay_template(template):
    """The two exact 4 s scenes are static at all 100 frame indices."""
    for index in range(100):
        yield index / 25, template


def execute(scene, condition, route, model, directory, warmup=False):
    # This explicit check precedes either run; the adapter independently checks
    # the exact local bytes again before passing them to OpenCV.
    with model.open("rb") as handle:
        if model.stat().st_size != MODEL_SIZE_BYTES or hashlib.file_digest(handle, "sha256").hexdigest() != MODEL_SHA256:
            raise ValueError("unexpected model")
    tracemalloc.start()
    shape = SCENES[scene]
    indices, period = CONDITIONS[condition]
    origin = np.empty((6, *shape), dtype=np.uint8)
    origin.fill(0)
    worker = SupervisedWorker(shape, str(model), scene=scene, warmup=warmup) if route == "candidate" else None
    scheduler = Scheduler(worker)
    detector = None
    decoded = offered = 0
    snapshots = []
    closed = None
    try:
        if worker is None:
            detector = make_detector(model)
            source_frames, boxes = regression_source(scene)
            settings = environment()
        else:
            # Recover the exact source template before either slot is leased.
            if digest(worker.slots[0]) != worker.ready["template_hash"]:
                raise RuntimeError("source template was not transferred intact")
            # Use a reserved origin slot as the immutable template first; after
            # copy-in each reused origin slot still holds the same static image.
            np.copyto(origin[0], worker.slots[0])
            worker.slots[1].fill(0)
            source_frames = replay_template(origin[0])
            boxes, settings = worker.ready["boxes"], worker.ready["environment"]
        epoch = time.monotonic_ns()
        for index, (timestamp, source) in enumerate(source_frames):
            decoded += 1
            if offered == len(indices) or index != indices[offered]:
                continue
            target = epoch + offered * period
            wait_until(target, scheduler)
            loan = origin[index % 6]
            np.copyto(loan, source)
            del source
            if worker is None:
                row = Offer("regression", index, round(timestamp * NS), target)
                scheduler.rows.append(row)
                row.admitted = time.monotonic_ns()
                row.hash = digest(loan)
                scheduler.publish(row, infer(detector, loan))
            else:
                scheduler.offer(index, round(timestamp * NS), target, loan)
            offered += 1
            if offered in {math.ceil(len(indices) * p / 4) for p in (1, 2, 3, 4)}:
                current, _ = proc_memory(os.getpid())
                snapshots.append(current + (worker.rss() if worker else 0))
        deadline = time.monotonic() + 30
        while scheduler.active is not None:
            if time.monotonic() >= deadline:
                raise TimeoutError("drain deadline exceeded")
            scheduler.collect(0.1)
    finally:
        if worker is not None:
            closed = worker.close()
    child_usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    rows = [asdict(row) for row in scheduler.rows]
    durations = measure(rows)
    rss = peak_rss() + max(
        worker.child_hwm if worker else 0, child_usage.ru_maxrss * 1024,
    )
    python_peak = tracemalloc.get_traced_memory()[1] + (worker.python_peak if worker else 0)
    tracemalloc.stop()
    cpu = time.process_time() + child_usage.ru_utime + child_usage.ru_stime
    causes = Counter(row["cause"] for row in rows)
    frame_bytes = origin[0].nbytes
    result = dict(
        environment=settings, model=MODEL_SHA256, rows=rows,
        decoded=decoded, eligible=len(indices), offered=offered, causes=causes,
        admitted=sum(row["admitted"] is not None for row in rows),
        inferred=sum(row["result"] is not None for row in rows),
        published=sum(row["published"] is not None for row in rows),
        late=scheduler.late, late_count=scheduler.late_count,
        copies_into_origin=offered, copies_into_shared=scheduler.copies,
        bgr_bytes=frame_bytes, dtype=str(origin.dtype), strides=origin[0].strides,
        own_bgr_bytes=origin.nbytes + (worker.slots.nbytes if worker else 0),
        # The source generator yields a BGR allocation; STOP also keeps its template.
        renderer_scratch_bound=frame_bytes * (2 if scene == "stop" else 1),
        letterbox_bytes=0 if scene == "stop" else 640 * 640 * 3,
        blob_bytes=max((r["result"]["blob_bytes"] for r in rows if r["result"]), default=0),
        output_bytes=max((r["result"]["output_bytes"] for r in rows if r["result"]), default=0),
        result_ipc_bytes=worker.ipc_bytes if worker else 0, shared_bgr_ipc_copies=0,
        startup_template_copies=2 if worker else 0,
        warmup_forwards=int(bool(worker and warmup)),
        warmup_wall_ns=worker.ready.get("warmup_wall_ns") if worker else None,
        warmup_cpu_ns=worker.ready.get("warmup_cpu_ns") if worker else None,
        rss_peak_sum=rss, rss_quartiles=snapshots,
        rss_growth=max(snapshots) - snapshots[0],
        python_peak_sum=python_peak, cpu_sec=cpu, close=closed, **durations,
    )
    if not decoded == 100 or not offered == len(indices) or None in causes:
        raise RuntimeError("unreconciled trace")
    result["evaluation"] = evaluate(scene, rows, directory, boxes)
    if (directory / "predictions.jsonl").stat().st_size > MAX_EXPORT or scheduler.late_count > MAX_LATE:
        result["error"] = "trace_budget"
    write_trace(directory / "trace.json", result)


def paired_report(ref, cand, condition):
    if "error" in ref or "error" in cand:
        return {"pass": False, "error": "trace_budget"}
    rmap, cmap = (
        {(row["session"], row["index"]): row for row in trace["rows"]} for trace in (ref, cand)
    )
    rkeys, ckeys = ({key for key, row in table.items() if row["result"]} for table in (rmap, cmap))
    common = rkeys & ckeys
    differences = []
    for key in sorted(common):
        left, right = rmap[key]["result"], cmap[key]["result"]
        if any(left[field] != right[field] for field in ("frame_hash", "objects")):
            differences.append(key)

    def within(name, field, scale, extra):
        a, b = ref[name][field], cand[name][field]
        return a is not None and b is not None and b <= scale * a + extra

    def valid(trace):
        return (
            trace["offered"] == sum(trace["causes"].values()) == len(trace["rows"])
            and trace["decoded"] >= trace["eligible"] >= trace["offered"]
            and trace["published"] <= trace["inferred"] <= trace["admitted"] <= trace["offered"]
            and trace["late_count"] == 0
        )

    p_coverage = len(common) / ref["offered"]
    checks = dict(
        offered=rmap.keys() == cmap.keys() and valid(ref) and valid(cand),
        parity=bool(common) and not differences and ref["model"] == cand["model"],
        coverage=condition == "saturated" or (
            p_coverage >= 0.95 and all(trace["coverage"] >= 0.95 and trace["F"]["99"]["age_ns"] is not None
                                      for trace in (ref, cand))
        ),
        ownership=cand["own_bgr_bytes"] <= 8 * cand["bgr_bytes"]
        and cand["copies_into_shared"] <= cand["offered"],
        rss=cand["rss_peak_sum"] <= ref["rss_peak_sum"] + 64 * MIB
        and cand["rss_growth"] <= 8 * MIB,
        python=cand["python_peak_sum"] <= ref["python_peak_sum"] + 16 * MIB,
        cpu=cand["cpu_sec"] <= min(1.30 * ref["cpu_sec"], ref["cpu_sec"] + 3.0),
        age_p99=within("age", "99", 1, 150_000_000),
        age_max=within("age", "max", 1, 500_000_000),
        interval_p99=within("interval", "99", 1.20, 50_000_000),
        interval_max=within("interval", "max", 2, 0),
        close=valid_close(cand["close"], 0),
        saturation_observed=condition != "saturated" or cand["causes"].get("replaced", 0) > 0,
    )
    return dict(
        checks=checks, passed=all(checks.values()), differences=differences, p_coverage=p_coverage,
        inferred_coverage=[len(rkeys) / ref["offered"], len(ckeys) / cand["offered"]],
        jaccard=len(common) / len(rkeys | ckeys) if rkeys | ckeys else None,
        reference_only=[(key, cmap[key]["cause"]) for key in sorted(rkeys - ckeys)],
        candidate_only=[(key, rmap[key]["cause"]) for key in sorted(ckeys - rkeys)],
        result_hashes=[(key, digest(json_bytes(rmap[key]["result"]["objects"])),
                        digest(json_bytes(cmap[key]["result"]["objects"]))) for key in sorted(common)],
    )


def valid_close(data, exitcode):
    return (
        data["elapsed_ns"] <= 3 * NS and data.get("exitcode") == exitcode
        and data["fault"] == (None if exitcode == 0 else "timeout")
        and not data["alive"] and data["channel_closed"] and data["reaped"]
        and data["pid_absent"] and data["probe_gate_closed"] and not data["descendants"]
    )


def matrix(model, directory, warmup=False):
    results = {}
    for scene in SCENES:
        for condition in CONDITIONS:
            for rep, order in enumerate((("reference", "candidate"), ("candidate", "reference"),
                                         ("reference", "candidate")), 1):
                traces = {}
                for route in order:
                    work = directory / f"{scene}-{condition}-{rep}-{route}"
                    work.mkdir()
                    entrypoint = [__file__]
                    if route == "candidate":
                        # A file-backed __main__ is replayed by multiprocessing
                        # spawn. The worker needs its own module, not this CLI
                        # and its evaluator imports.
                        entrypoint = [
                            "-c",
                            "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                            "from concurrency_r3_runner import main; sys.exit(main())",
                            str(Path(__file__).resolve().parent),
                        ]
                    subprocess.run(
                        [sys.executable, *entrypoint, str(model), str(work), "--single",
                         scene, condition, route] + (["--warmup"] if warmup else []),
                        check=True, timeout=180,
                    )
                    traces[route] = json.loads((work / "trace.json").read_bytes())
                key = f"{scene}-{condition}-{rep}"
                results[key] = paired_report(traces["reference"], traces["candidate"], condition)
                print(key, results[key].get("checks", results[key]), flush=True)
    (directory / "pairs.json").write_bytes(json_bytes(results))
    return all(pair.get("passed") for pair in results.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--single", nargs=3)
    parser.add_argument("--warmup", action="store_true")
    args = parser.parse_args()
    if args.single:
        execute(*args.single, args.model.resolve(), args.directory, warmup=args.warmup)
        return 0
    return 0 if matrix(args.model.resolve(), args.directory, warmup=args.warmup) else 1


if __name__ == "__main__":
    sys.exit(main())
