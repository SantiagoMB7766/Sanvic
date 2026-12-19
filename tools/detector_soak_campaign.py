"""Opt-in Windows ABBA instrumentation comparison and extended trace."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
import tempfile

from sanvic import detection
from sanvic.object_dataset import new_output
from tools.detector_soak_summary import _summarize
from tools.detector_soak_trace_review import _read, review
from tools.physical_host_preflight import checkout_revision

_ROOT = Path(__file__).resolve().parents[1]
_SHORT_ORDER = ("control", "trace", "trace", "control")
_GUID = re.compile(rb"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def _power_plan() -> str:
    result = subprocess.run(
        ["powercfg", "/getactivescheme"], capture_output=True, check=True, timeout=10,
    )
    matches = _GUID.findall(result.stdout)
    if len(matches) != 1:
        raise ValueError("Cannot identify active Windows power plan")
    return matches[0].decode("ascii").lower()


def _signature(report):
    return tuple(report[key] for key in ("revision", "environment", "inputs_sha256"))


def _check_profile(report, revision, blocks, cycles):
    cost = _summarize(report, detection)
    if (report["revision"] != revision or report["environment"]["os"] != "Windows"
            or len(report["blocks"]) != blocks or report["cycles_per_block"] != cycles
            or report["retention"] != 16 or not cost["deterministic"]
            or not cost["memory_available"]):
        raise ValueError("Unexpected diagnostic profile")
    return cost


def summarize_short(profiles: list[dict]) -> dict:
    """Compare four separate process runs; no significance or causal claim."""
    if [row["mode"] for row in profiles] != list(_SHORT_ORDER):
        raise ValueError("Unexpected ABBA order")
    first = profiles[0]
    for row in profiles:
        if (row["plan"] != first["plan"]
                or _signature(row["report"]) != _signature(first["report"])
                or len(row["report"]["blocks"]) != 3
                or row["report"]["cycles_per_block"] != 2
                or row["report"]["retention"] != 16
                or row["report"]["forwards"] != 18
                or [x["output_sha256"] for x in row["report"]["blocks"]]
                != [x["output_sha256"] for x in first["report"]["blocks"]]):
            raise ValueError("Non-comparable short profiles")
    control = [row["cost"]["mean_inference_ms"] for row in profiles if row["mode"] == "control"]
    traced = [row["cost"]["mean_inference_ms"] for row in profiles if row["mode"] == "trace"]
    if min(control + traced) <= 0:
        raise ValueError("Unmeasurable inference cost")
    return dict(
        order=list(_SHORT_ORDER), control_ms=control, trace_ms=traced,
        median_control_ms=median(control), median_trace_ms=median(traced),
        relative_median_delta=median(traced) / median(control) - 1,
        independent_processes=4, forwards=72, causal_attribution=False,
    )


def _run(folder, model, mode, blocks, cycles, revision, plan):
    if checkout_revision() != revision or _power_plan() != plan:
        raise ValueError("Checkout or power plan changed before run")
    folder.mkdir()
    report_path = folder / "soak.json"
    trace_path = folder / "trace.json"
    module = "tools.detector_soak_trace" if mode == "trace" else "tools.detector_soak"
    command = [sys.executable, "-m", module, "--model", str(model),
               "--report", str(report_path), "--blocks", str(blocks), "--cycles", str(cycles)]
    if mode == "trace":
        command += ["--trace", str(trace_path), "--period-ms", "500"]
    else:
        command += ["--detector", "yolox-s", "--retention", "16"]
    subprocess.run(
        command, cwd=_ROOT, check=True, timeout=180 if blocks == 3 else 2700,
        env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
    )
    _, report = _read(report_path)
    cost = _check_profile(report, revision, blocks, cycles)
    trace = None
    if mode == "trace":
        trace = review(report_path, trace_path)
        _, raw_trace = _read(trace_path)
        if (not trace["telemetry_available"]
                or any(sample["ac_connected"] is not True for sample in raw_trace["samples"])):
            raise ValueError("Missing telemetry or AC observation")
    if checkout_revision() != revision or _power_plan() != plan:
        raise ValueError("Checkout or power plan changed after run")
    return dict(mode=mode, report=report, cost=cost, trace=trace, plan=plan)


def run_campaign(model: Path, *, extended: bool = False) -> Path:
    if platform.system() != "Windows":
        raise ValueError("Native Windows is required")
    revision = checkout_revision()
    if (not revision["sha"] or revision["tracked_changes"] is not False
            or revision["untracked_files"] is not False):
        raise ValueError("A clean Git checkout is required")
    model = model.resolve(strict=True)
    detection._verified_model_bytes(model, detection.MODEL_SIZE_BYTES, detection.MODEL_SHA256)
    plan = _power_plan()
    reports = _ROOT / "reports"
    reports.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="o03-pdh-", dir=reports))
    print("Local reports:", folder.relative_to(_ROOT), flush=True)
    profiles = []
    for i, mode in enumerate(_SHORT_ORDER):
        print(f"Short {i + 1}/4: {mode}", flush=True)
        profiles.append(_run(folder / f"{i + 1:02d}-{mode}", model, mode, 3, 2, revision, plan))
    result = summarize_short(profiles)
    result.update(revision=revision["sha"], power_plan_guid=plan,
                  environment=profiles[0]["report"]["environment"])
    with new_output(folder / "short-summary.json") as destination:
        json.dump(result, destination, allow_nan=False, indent=2)
        destination.write("\n")
    if extended:
        print("Extended: 3600 forwards with synchronized PDH", flush=True)
        long = _run(folder / "05-extended", model, "trace", 60, 20, revision, plan)
        if _signature(long["report"]) != _signature(profiles[0]["report"]):
            raise ValueError("Extended run changed recorded conditions")
        with new_output(folder / "extended-summary.json") as destination:
            json.dump(long["trace"], destination, allow_nan=False, indent=2)
            destination.write("\n")
    print("Local reports:", folder.relative_to(_ROOT), flush=True)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--model", type=Path, default=_ROOT / "models/public/yolox_s.onnx")
    parser.add_argument("--extended", action="store_true",
                        help="After a valid ABBA comparison, run the extended PDH profile")
    args = parser.parse_args()
    try:
        run_campaign(args.model, extended=args.extended)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
