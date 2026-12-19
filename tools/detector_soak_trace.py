"""Opt-in Windows CPU telemetry for the existing synthetic soak.

PDH values are interval counters, not measurements of the detector thread.
No temperature, physical core assignment or energy is inferred.
"""

import argparse
from bisect import bisect_left
import ctypes
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
from threading import Event, Thread
from time import perf_counter_ns, thread_time_ns

# PDH_FMT_DOUBLE | PDH_FMT_NOCAP100 (performance can exceed nominal).
_FORMAT = 0x00008200
_COUNTERS = {
    "processor_performance_pct": r"\Processor Information(_Total)\% Processor Performance",
    "processor_utility_pct": r"\Processor Information(_Total)\% Processor Utility",
    "processor_frequency_mhz": r"\Processor Information(_Total)\Processor Frequency",
}
_MAX_SAMPLES = 5400


class _CounterValue(ctypes.Structure):
    _fields_ = [("status", ctypes.c_uint32), ("value", ctypes.c_double)]


class _PowerStatus(ctypes.Structure):
    _fields_ = [
        ("ac", ctypes.c_ubyte), ("battery_flag", ctypes.c_ubyte),
        ("battery_percent", ctypes.c_ubyte), ("system_status", ctypes.c_ubyte),
        ("battery_life", ctypes.c_uint32), ("battery_full_life", ctypes.c_uint32),
    ]


def _signature(dll, name, args, result=ctypes.c_long):
    function = getattr(dll, name)
    function.argtypes = args
    function.restype = result
    return function


class WindowsCounters:
    """One native PDH query; unsupported counters stay explicitly null."""

    def __init__(self):
        if platform.system() != "Windows":
            raise ValueError("Native Windows is required")
        self.pdh = ctypes.WinDLL("pdh")
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = ctypes.c_void_p
        pointer = ctypes.POINTER
        self.query = handle()
        self.open = _signature(self.pdh, "PdhOpenQueryW",
                               [ctypes.c_wchar_p, ctypes.c_size_t, pointer(handle)])
        self.add = _signature(self.pdh, "PdhAddEnglishCounterW",
                              [handle, ctypes.c_wchar_p, ctypes.c_size_t, pointer(handle)])
        self.collect = _signature(self.pdh, "PdhCollectQueryData", [handle])
        self.get = _signature(self.pdh, "PdhGetFormattedCounterValue",
                              [handle, ctypes.c_uint32, pointer(ctypes.c_uint32),
                               pointer(_CounterValue)])
        self.close_query = _signature(self.pdh, "PdhCloseQuery", [handle])
        self.power = _signature(kernel, "GetSystemPowerStatus",
                                [pointer(_PowerStatus)], ctypes.c_int)
        self.handles = {}
        self.status = {}
        if self.open(None, 0, ctypes.byref(self.query)):
            raise OSError("PdhOpenQueryW failed")
        try:
            for name, path in _COUNTERS.items():
                counter = handle()
                status = self.add(self.query, path, 0, ctypes.byref(counter))
                self.status[name] = status & 0xFFFFFFFF
                if status == 0:
                    self.handles[name] = counter
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.query:
            self.close_query(self.query)
            self.query = ctypes.c_void_p()

    def sample(self):
        start = perf_counter_ns()
        status = self.collect(self.query)
        end = perf_counter_ns()
        values = dict.fromkeys(_COUNTERS)
        if status == 0:
            for name, handle in self.handles.items():
                value = _CounterValue()
                if (self.get(handle, _FORMAT, None, ctypes.byref(value)) == 0
                        and value.status in (0, 1)
                        and math.isfinite(value.value) and value.value >= 0):
                    values[name] = value.value
        power = _PowerStatus()
        ac = None
        if self.power(ctypes.byref(power)) and power.ac in (0, 1):
            ac = bool(power.ac)
        return {
            "collect_start_ns": start, "collect_end_ns": end,
            "collect_status": status & 0xFFFFFFFF, "values": values,
            "ac_connected": ac, "power_sample_ns": perf_counter_ns(),
        }


def align_intervals(blocks: list[dict], samples: list[dict]) -> list[dict]:
    """Only counter intervals wholly inside a block, without interpolation.

    Each interval is conservatively bracketed by the previous collection's
    start and current collection's end. The first collection is a baseline.
    Overlapping brackets are not counted twice. Coverage is bracket coverage,
    not a claim that the counter measured every instant.
    """
    starts = [row["collect_start_ns"] for row in samples]
    if any(row["collect_end_ns"] < row["collect_start_ns"] for row in samples):
        raise ValueError("Reversed collection")
    if any(left["collect_end_ns"] > right["collect_start_ns"]
           for left, right in zip(samples, samples[1:])):
        raise ValueError("Overlapping or unordered collections")
    if any(row["end_ns"] <= row["start_ns"] for row in blocks):
        raise ValueError("Invalid block")
    if any(left["end_ns"] > right["start_ns"] for left, right in zip(blocks, blocks[1:])):
        raise ValueError("Overlapping or unordered blocks")
    result = []
    for block in blocks:
        start, end = block["start_ns"], block["end_ns"]
        i = bisect_left(starts, start) + 1
        indices = []
        last_end = start
        covered = 0
        while i < len(samples) and samples[i]["collect_end_ns"] <= end:
            if samples[i - 1]["collect_status"] == samples[i]["collect_status"] == 0:
                lo, hi = starts[i - 1], samples[i]["collect_end_ns"]
                covered += max(0, hi - max(lo, last_end))
                last_end = hi
                indices.append(i)
            i += 1
        result.append({
            **block, "interval_sample_indices": indices,
            "bracket_coverage_ns": covered,
        })
    return result


def performance_coverage(blocks: list[dict], samples: list[dict]) -> list[int]:
    """Count only assigned, finite, nonnegative performance measurements."""
    return [
        sum(
            (value := samples[index]["values"]["processor_performance_pct"]) is not None
            and math.isfinite(value) and value >= 0
            for index in block["interval_sample_indices"]
        )
        for block in blocks
    ]


def _collect(counters, stop, samples, errors, stats, period):
    cpu = thread_time_ns()
    started = perf_counter_ns()
    try:
        while not stop.is_set() and len(samples) < _MAX_SAMPLES:
            samples.append(counters.sample())
            if stop.wait(period):
                break
        if len(samples) == _MAX_SAMPLES:
            errors.append("Sample budget exhausted")
    except Exception as error:
        errors.append(type(error).__name__)
    finally:
        stats.update(thread_cpu_ns=thread_time_ns() - cpu,
                     wall_ns=perf_counter_ns() - started)


def main(argv: list[str] | None = None) -> int:
    from sanvic.object_dataset import new_output
    from tools import detector_soak

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--blocks", type=int, default=3)
    parser.add_argument("--cycles", type=int, default=2)
    parser.add_argument("--period-ms", type=int, default=500)
    args = parser.parse_args(argv)
    if not 250 <= args.period_ms <= 5000 or args.report.resolve() == args.trace.resolve():
        parser.error("Invalid period or output paths")
    if not 2 <= args.blocks <= 60 or not 1 <= args.cycles <= 20:
        parser.error("Trace budget exceeds 60 blocks of 20 cycles")
    if args.report.exists() or args.trace.exists():
        parser.error("Outputs must be new")
    blocks, samples, errors = [], [], []
    stats = {}
    stop = Event()

    def observe(block, start, end):
        blocks.append(dict(block=block, start_ns=start, end_ns=end))

    with new_output(args.trace) as destination:
        counters = WindowsCounters()
        thread = Thread(target=_collect,
                        args=(counters, stop, samples, errors, stats, args.period_ms / 1000),
                        daemon=True)
        thread.start()
        try:
            status = detector_soak.main([
                "--detector", "yolox-s", "--model", str(args.model),
                "--report", str(args.report), "--blocks", str(args.blocks),
                "--cycles", str(args.cycles),
            ], block_observer=observe)
        finally:
            stop.set()
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("Counter thread did not terminate")
            counters.close()
        aligned = align_intervals(blocks, samples)
        counts = performance_coverage(aligned, samples)
        for block, count in zip(aligned, counts):
            block["valid_performance_intervals"] = count
        report = {
            "kind": "windows_detector_soak_trace", "schema_version": 1,
            "soak_sha256": sha256(args.report.read_bytes()).hexdigest(),
            "clock": "perf_counter_ns", "period_ms": args.period_ms,
            "counter_add_status": counters.status, "samples": samples,
            "blocks": aligned, "sampler": stats, "errors": errors,
            "temperature_c": None, "detector_core_assignment": None,
            "energy_j": None, "soak_exit_code": status,
            "telemetry_available": bool(counts) and all(counts) and not errors,
        }
        json.dump(report, destination, allow_nan=False, indent=2)
        destination.write("\n")
    return 0 if status == 0 and report["telemetry_available"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
