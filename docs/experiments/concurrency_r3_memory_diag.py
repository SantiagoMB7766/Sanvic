"""DIAG-M-R3-MEM-20261209: attribute r3 memory and CPU costs.

Separate laboratory diagnostic, not a candidate acceptance run. It measures,
for three descriptive repetitions on a hosted Linux runner:

* child-process memory after spawn, heavy imports, model load and shared slots;
* parent and child RSS, PSS, USS and private/shared split by phase, with the
  clock offset between the two readings;
* combined RSS versus combined PSS (an explicit double-count estimate);
* reference and candidate CPU per completed forward, cold and warm;
* result IPC bytes versus control traffic, and sampling/supervisor cost.

It never loads or edits the r3 candidate, changes runtime, defaults, contracts
or the +64 MiB budget. ``#176`` remains frozen at ``43f4ddc``.
"""

import argparse
import ctypes
import json
import math
import multiprocessing
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from concurrency_r3_memory_child import child_main, json_bytes, read_stat, snapshot

MIB = 1024 * 1024
SCENES = {"stop": (640, 640, 3), "rectangle": (360, 640, 3)}
VARIANTS = ("bare", "imports", "model", "worker", "reference")
PERCENTILES = (25, 50, 75, 100)
MEMORY_FIELDS = ("rss_status", "hwm_status", "pss", "uss", "pss_anon", "pss_file",
                 "pss_shmem", "private_clean", "private_dirty", "private_hugetlb",
                 "shared_clean", "shared_dirty")


def quantile_index(total, percentile):
    return max(0, math.ceil(total * percentile / 100) - 1)


def parent_snapshot(child_pid):
    """Sample the supervisor and the child in one declared ordering."""

    before = time.monotonic_ns()
    parent = snapshot(os.getpid())
    after_parent = time.monotonic_ns()
    try:
        child = snapshot(child_pid)
        error = None
    except (FileNotFoundError, ProcessLookupError):
        child = None
        error = "child_absent"
    after_child = time.monotonic_ns()
    return {
        "parent": parent,
        "child": child,
        "child_error": error,
        "monotonic": {
            "before_parent_ns": before,
            "after_parent_ns": after_parent,
            "after_child_ns": after_child,
            "parent_sampling_ns": after_parent - before,
            "child_sampling_ns": after_child - after_parent,
        },
    }


def combine(record):
    parent = record["parent_view"]["parent"]
    child = record["parent_view"]["child"]
    if child is None:
        record["combined"] = None
        return record
    parent_pss, child_pss = parent.get("pss"), child.get("pss")
    parent_rss, child_rss = parent.get("rss_status"), child.get("rss_status")
    combined_pss = None if parent_pss is None or child_pss is None else parent_pss + child_pss
    combined_rss = None if parent_rss is None or child_rss is None else parent_rss + child_rss
    record["combined"] = {
        "pss_sum": combined_pss,
        "rss_sum": combined_rss,
        "uss_sum": sum_optional(parent.get("uss"), child.get("uss")),
        "hwm_sum": sum_optional(parent.get("hwm_status"), child.get("hwm_status")),
        "rss_minus_pss": None if combined_pss is None or combined_rss is None else combined_rss - combined_pss,
    }
    return record


def sum_optional(left, right):
    return None if left is None or right is None else left + right


def run_case(context, variant, scene, model_path, forwards, repetition):
    shape = SCENES[scene]
    pre_spawn = snapshot(os.getpid())
    storage = None
    if variant == "worker":
        storage = context.RawArray(ctypes.c_ubyte, 2 * int(math.prod(shape)))
    parent_conn, child_conn = context.Pipe()
    config = json_bytes({
        "variant": variant, "scene": scene, "forwards": forwards,
        "model_path": model_path,
    })
    process = context.Process(target=child_main, args=(child_conn, config, storage))
    supervisor_start_ticks, _ = read_stat(os.getpid())
    started = time.monotonic_ns()
    process.start()
    child_conn.close()
    child_pid = process.pid
    records = []
    report = None
    ipc_child_to_parent = ipc_parent_to_child = 0
    ipc_forward = ipc_control = 0
    sampling_ns = 0
    sampling_count = 0
    try:
        while True:
            if not parent_conn.poll(45):
                raise TimeoutError(f"{variant}/{scene}: phase deadline exceeded")
            raw = parent_conn.recv_bytes()
            received = time.monotonic_ns()
            ipc_child_to_parent += len(raw)
            message = json.loads(raw)
            view = parent_snapshot(child_pid)
            sampling_ns += (view["monotonic"]["after_child_ns"]
                            - view["monotonic"]["before_parent_ns"])
            sampling_count += 1
            kind = message["kind"]
            if kind == "phase":
                record = {
                    "kind": "phase",
                    "phase": message["snapshot"]["phase"],
                    "child_clock_ns": message["snapshot"]["monotonic_ns"],
                    "parent_received_ns": received,
                    "parent_view": view,
                    "child_snapshot": message["snapshot"],
                }
                if "forward_index" in message["snapshot"]:
                    record["forward_index"] = message["snapshot"]["forward_index"]
                records.append(combine(record))
                parent_conn.send_bytes(b"C")
                ipc_parent_to_child += 1
                if record["phase"] == "ready":
                    parent_conn.send_bytes(b"F")
                    ipc_parent_to_child += 1
                ipc_control += len(raw)
            elif kind == "forward":
                record = {
                    "kind": "forward",
                    "phase": message["snapshot"]["phase"],
                    "forward_index": message["snapshot"]["forward_index"],
                    "child_clock_ns": message["snapshot"]["monotonic_ns"],
                    "parent_received_ns": received,
                    "parent_view": view,
                    "child_snapshot": message["snapshot"],
                    "forward": message["forward"],
                }
                records.append(combine(record))
                parent_conn.send_bytes(b"C")
                ipc_parent_to_child += 1
                if record["forward_index"] + 1 < forwards:
                    parent_conn.send_bytes(b"F")
                    ipc_parent_to_child += 1
                ipc_forward += len(json_bytes(message["forward"]))
                ipc_control += len(raw) - len(json_bytes(message["forward"]))
            elif kind == "end":
                report = message["report"]
                parent_conn.send_bytes(b"C")
                ipc_parent_to_child += 1
                ipc_control += len(raw)
                break
            else:
                raise RuntimeError(f"unexpected message {kind!r}")
        process.join(timeout=30)
        if process.is_alive():
            raise TimeoutError(f"{variant}/{scene} child did not exit")
        exitcode = process.exitcode
        expected = forwards if variant in ("worker", "reference") else 0
        if exitcode != 0 or report is None or len(report["forwards"]) != expected:
            raise RuntimeError(f"{variant}/{scene}: incomplete diagnostic, exit={exitcode}")
    finally:
        parent_conn.close()
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join(timeout=2)
        process.close()
    supervisor_end_ticks, _ = read_stat(os.getpid())
    supervisor_quantum = 1 / os.sysconf("SC_CLK_TCK")
    forwards_data = report["forwards"] if report else []
    return {
        "repetition": repetition,
        "variant": variant,
        "scene": scene,
        "child_pid": child_pid,
        "supervisor_pid": os.getpid(),
        "exitcode": exitcode,
        "child_absent_after_join": not Path(f"/proc/{child_pid}").exists(),
        "pre_spawn": pre_spawn,
        "wall_ns": time.monotonic_ns() - started,
        "records": records,
        "forwards": forwards_data,
        "child_report": report,
        "ipc": {
            "child_to_parent_bytes": ipc_child_to_parent,
            "parent_to_child_bytes": ipc_parent_to_child,
            "forward_result_bytes": ipc_forward,
            "control_bytes": ipc_control,
        },
        "supervisor": {
            "cpu_ticks": supervisor_end_ticks - supervisor_start_ticks,
            "cpu_sec": (supervisor_end_ticks - supervisor_start_ticks) * supervisor_quantum,
            "quantum_ns": int(supervisor_quantum * 1_000_000_000),
            "sampling_ns": sampling_ns,
            "sampling_count": sampling_count,
        },
    }


def median(values):
    values = [value for value in values if value is not None]
    return statistics.median(values) if values else None


def phase_map(case):
    mapping = {}
    for record in case["records"]:
        mapping.setdefault(record["phase"], []).append(record)
    return mapping


def forward_cpu(case):
    values = case["forwards"]
    cold = [entry["cpu_sec"] for entry in values if entry["cold"]]
    warm = [entry["cpu_sec"] for entry in values if not entry["cold"]]
    return {
        "count": len(values),
        "cold_sec": median(cold),
        "warm_sec": median(warm),
        "all_sec": median([entry["cpu_sec"] for entry in values]),
        "ticks": [entry["cpu_ticks"] for entry in values],
        "total_ticks": sum(entry["cpu_ticks"] for entry in values),
        "warm_iqr_sec": statistics.quantiles(warm, n=4, method="inclusive")[2]
        - statistics.quantiles(warm, n=4, method="inclusive")[0] if len(warm) > 1 else None,
        "wall_sec": median([entry["wall_ns"] / 1e9 for entry in values]),
    }


def memory_point(record):
    child = record.get("child_snapshot")
    if child is None:
        return None
    point = {field: child.get(field) for field in MEMORY_FIELDS}
    point["x"] = {
        "pss_sum": record["combined"]["pss_sum"] if record.get("combined") else None,
        "rss_sum": record["combined"]["rss_sum"] if record.get("combined") else None,
        "rss_minus_pss": record["combined"]["rss_minus_pss"] if record.get("combined") else None,
    }
    clock = record.get("parent_view", {}).get("monotonic", {})
    point["clock"] = {
        "skew_before_ns": clock.get("before_parent_ns", 0) - record["child_clock_ns"],
        "skew_after_ns": clock.get("after_child_ns", 0) - record["child_clock_ns"],
    }
    return point


def summarize(scene_cases):
    """Descriptive medians over repetitions; no statistical precision claim."""

    grouped = {}
    for case in scene_cases:
        grouped.setdefault(case["variant"], []).append(case)
    summary = {}
    for variant, cases in grouped.items():
        phases = {}
        for case in cases:
            for phase, records in phase_map(case).items():
                point = memory_point(records[-1])
                if point is None:
                    continue
                bucket = phases.setdefault(phase, {field: [] for field in MEMORY_FIELDS})
                bucket.setdefault("x", {"pss_sum": [], "rss_sum": [], "rss_minus_pss": []})
                bucket.setdefault("clock", {"skew_before_ns": [], "skew_after_ns": []})
                for field in MEMORY_FIELDS:
                    bucket[field].append(point[field])
                for field in bucket["x"]:
                    bucket["x"][field].append(point["x"][field])
                for field in bucket["clock"]:
                    bucket["clock"][field].append(point["clock"][field])
        phase_medians = {}
        for phase, values in phases.items():
            phase_medians[phase] = {field: median(values[field]) for field in MEMORY_FIELDS}
            phase_medians[phase]["x"] = {field: median(values["x"][field]) for field in values["x"]}
            phase_medians[phase]["clock"] = {
                field: median(values["clock"][field]) for field in values["clock"]
            }
        summary[variant] = {
            "cases": len(cases),
            "phases": phase_medians,
            "cpu_per_forward": forward_cpu_bundle(cases),
            "shared_bgr_bytes": median([
                case["child_report"]["shared_bgr_bytes"]
                for case in cases if case["child_report"]
            ]),
            "ipc_median": {
                field: median([case["ipc"][field] for case in cases])
                for field in ("child_to_parent_bytes", "parent_to_child_bytes",
                              "forward_result_bytes", "control_bytes")
            },
            "supervisor_cpu_sec": median([case["supervisor"]["cpu_sec"] for case in cases]),
            "supervisor_sampling_ms": median(
                [case["supervisor"]["sampling_ns"] / 1e6 for case in cases]
            ),
            "wall_sec": median([case["wall_ns"] / 1e9 for case in cases]),
        }
    return summary


def forward_cpu_bundle(cases):
    values = [forward_cpu(case) for case in cases if case["forwards"]]
    if not values:
        return None
    return {
        "count": median([entry["count"] for entry in values]),
        "cold_sec": median([entry["cold_sec"] for entry in values]),
        "warm_sec": median([entry["warm_sec"] for entry in values]),
        "all_sec": median([entry["all_sec"] for entry in values]),
        "warm_iqr_sec": median([entry["warm_iqr_sec"] for entry in values]),
        "wall_sec": median([entry["wall_sec"] for entry in values]),
    }


def quartiles(case, forwards):
    ordered = [record for record in case["records"] if record["kind"] == "forward"]
    values = []
    for percentile in PERCENTILES:
        index = quantile_index(forwards, percentile)
        if index < len(ordered):
            point = memory_point(ordered[index])
            values.append({"percentile": percentile, "index": index,
                           "pss_sum": point["x"]["pss_sum"],
                           "rss_sum": point["x"]["rss_sum"],
                           "rss_minus_pss": point["x"]["rss_minus_pss"]})
    return values


def deltas(summary):
    """Incremental child PSS by setup step, using median phase snapshots."""

    def pss(variant, phase):
        try:
            return summary[variant]["phases"][phase]["pss"]
        except KeyError:
            return None

    bare = pss("bare", "spawn")
    imports = pss("imports", "imports")
    model = pss("model", "model")
    slots = pss("worker", "slots")
    return {
        "spawn_bare_pss": bare,
        "imports_pss": imports,
        "model_pss": model,
        "worker_slots_pss": slots,
        "imports_delta": None if imports is None or bare is None else imports - bare,
        "model_delta": None if model is None or imports is None else model - imports,
        "slots_delta": None if slots is None or model is None else slots - model,
        "worker_setup_total": None if slots is None or bare is None else slots - bare,
    }


def sample_lab(runner, model_path, output, scene, condition, route):
    """Observe the unchanged laboratory outside its measured process tree."""
    output.mkdir()
    samples = []
    elapsed_sampling = 0
    cpu_before = time.process_time_ns()
    with subprocess.Popen(
        [sys.executable, str(runner), model_path, str(output), "--single", scene, condition, route],
        cwd=runner.parents[2],
    ) as process:
        try:
            deadline = time.monotonic() + 180
            while process.poll() is None:
                before = time.monotonic_ns()
                pid = process.pid
                try:
                    parent = snapshot(pid)
                    for child_pid in Path(f"/proc/{pid}/task/{pid}/children").read_text().split():
                        command = Path(f"/proc/{child_pid}/cmdline").read_bytes()
                        if b"multiprocessing.spawn" in command:
                            break
                    else:
                        child_pid = None
                    after_parent = time.monotonic_ns()
                    child = snapshot(child_pid) if child_pid else None
                    after_child = time.monotonic_ns()
                    samples.append(combine({"parent_view": {
                        "parent": parent, "child": child, "monotonic": {
                            "before_parent_ns": before, "after_parent_ns": after_parent,
                            "after_child_ns": after_child,
                        },
                    }}))
                except (FileNotFoundError, ProcessLookupError):
                    pass  # a process exited between procfs reads
                elapsed_sampling += time.monotonic_ns() - before
                if time.monotonic() > deadline:
                    raise TimeoutError(f"{scene}/{condition}/{route}: sampler deadline")
                time.sleep(0.05)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if process.returncode:
            raise RuntimeError(f"laboratory exited with {process.returncode}")

    trace = json.loads((output / "trace.json").read_bytes())
    paired = [sample["combined"] for sample in samples if sample["combined"] is not None]
    if "error" in trace or not samples or (route == "candidate" and not paired):
        raise RuntimeError(f"{scene}/{condition}/{route}: incomplete trace or samples")
    (output / "samples.json").write_bytes(json_bytes({
        "samples": samples,
        "sampler_cpu_ns": time.process_time_ns() - cpu_before,
        "sampler_elapsed_ns": elapsed_sampling,
    }))
    return {
        "inferred": trace["inferred"],
        "rss_peak_sum": trace["rss_peak_sum"],
        "rss_quartiles": trace["rss_quartiles"],
        "rss_growth": trace["rss_growth"],
        "cpu_sec": trace["cpu_sec"],
        "ipc_bytes": trace["result_ipc_bytes"],
        "shared_bgr_bytes": trace["own_bgr_bytes"] - 6 * trace["bgr_bytes"],
        "sample_peaks": {
            form: max((point[field] for point in points if point[field] is not None), default=None)
            for form, points, field in (
                ("parent_rss", [s["parent_view"]["parent"] for s in samples], "rss_status"),
                ("child_rss", [s["parent_view"]["child"] for s in samples
                               if s["parent_view"]["child"]], "rss_status"),
                ("combined_rss", paired, "rss_sum"),
                ("combined_pss", paired, "pss_sum"),
                ("combined_uss", paired, "uss_sum"),
            )
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path, help="verified YOLOX-S ONNX model")
    parser.add_argument("output", type=Path, help="output directory")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--forwards", type=int, default=12)
    parser.add_argument("--scenes", default="stop,rectangle")
    parser.add_argument("--frozen-runner", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    spaces = [name for name in args.scenes.split(",") if name]
    if not 1 <= args.forwards <= 100 or args.repetitions != 3 or not spaces:
        parser.error("requires three repetitions and 1–100 isolated forwards")
    args.model = args.model.resolve()
    args.output = args.output.resolve()
    context = multiprocessing.get_context("spawn")
    cases = []
    for repetition in range(args.repetitions):
        for scene in spaces:
            for variant in VARIANTS:
                case = run_case(context, variant, scene, str(args.model),
                                args.forwards, repetition)
                cases.append(case)
                print(f"rep {repetition} {scene} {variant}: "
                      f"{case['wall_ns'] / 1e9:.2f}s exit={case['exitcode']}", flush=True)
    environment = {
        "python": sys.version.split()[0],
        "platform": os.uname().sysname,
        "release": os.uname().release,
        "machine": os.uname().machine,
        "clock_ticks_per_sec": os.sysconf("SC_CLK_TCK"),
        "cpu_quantum_ns": int(1e9 / os.sysconf("SC_CLK_TCK")),
        "affinity": sorted(os.sched_getaffinity(0)),
    }
    scenes = {}
    for scene in spaces:
        scene_cases = [case for case in cases if case["scene"] == scene]
        summary = summarize(scene_cases)
        scenes[scene] = {
            "summary": summary,
            "deltas": deltas(summary),
            "quartiles": {
                variant: [quartiles(case, args.forwards) for case in scene_cases
                          if case["variant"] == variant]
                for variant in ("worker",)
            },
        }
    result = {
        "diagnostic": "DIAG-M-R3-MEM-20261209",
        "candidate": "43f4ddcc4fa6ffab5f54728659515d9bcb5a49c1 (frozen, untouched)",
        "base": "80efc41ff6fb076023fc9e3a6890575e3630fd86",
        "repetitions": args.repetitions,
        "forwards_per_case": args.forwards,
        "scenes": spaces,
        "environment": environment,
        "cases": cases,
        "summary": scenes,
        "limits": [
            "descriptive medians over three repetitions; no statistical precision inferred",
            "parent and child snapshots are ordered, not atomically simultaneous; skew reported",
            "smaps_rollup absent fields are null; USS = Private_Clean+Private_Dirty+Private_Hugetlb",
            "RSS and PSS are diagnostics; the +64 MiB r3 budget and all criteria remain unchanged",
            "worker omits CaptureProcess and scheduler machinery; supervisor cost reported separately",
        ],
    }
    (args.output / "diagnostic.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    laboratory = {}
    for scene in spaces:
        for condition in ("quiet", "saturated"):
            for rep in range(args.repetitions):
                routes = ("reference", "candidate") if rep != 1 else ("candidate", "reference")
                for route in routes:
                    key = f"{scene}-{condition}-{rep}-{route}"
                    laboratory[key] = sample_lab(args.frozen_runner.resolve(), str(args.model),
                                                 args.output / key, scene, condition, route)
                    print(key, laboratory[key], flush=True)
    (args.output / "frozen-summary.json").write_bytes(json_bytes(laboratory))
    print(json.dumps({scene: result["summary"][scene]["deltas"] for scene in spaces},
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
