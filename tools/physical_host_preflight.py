"""Synthetic-only host preparation; never opens media, camera or HTTP."""

import argparse
import ctypes
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.object_dataset import new_output
from sanvic.offline_physical_pipeline import PlaneEvidence, evaluate_physical_pipeline
from sanvic.offline_plane_projection import PlaneProjection, nominal_strip_coefficients
from sanvic.resources import peak_rss_bytes
from sanvic.temporal import SessionClock


class _MemoryCounters(ctypes.Structure):
    # DWORD is 32 bits even when C unsigned long is 64 bits on a test host.
    _fields_ = [('cb', ctypes.c_uint32), ('PageFaultCount', ctypes.c_uint32)] + [
        (name, ctypes.c_size_t) for name in (
            'PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
            'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
            'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage',
        )
    ]


def process_memory() -> dict:
    """Current-process resident memory; peaks cover its whole lifetime.

    Windows uses documented PROCESS_MEMORY_COUNTERS in bytes. Neither commit
    charge, Python allocation tracing nor frame payload is substituted for RSS.
    Native API failure is explicit; this function never opens another process.
    """
    method = 'win32_working_set' if sys.platform == 'win32' else 'getrusage_peak_rss'
    result = dict(method=method, status='unavailable', current_resident_bytes=None,
                  peak_resident_bytes=None, error_code=None)
    try:
        if sys.platform == 'win32':
            kernel = ctypes.WinDLL('kernel32', use_last_error=True, winmode=0x800)
            current = kernel.GetCurrentProcess
            current.argtypes, current.restype = [], ctypes.c_void_p
            read = kernel.K32GetProcessMemoryInfo
            read.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MemoryCounters), ctypes.c_uint32]
            read.restype = ctypes.c_int32
            counters = _MemoryCounters()
            counters.cb = ctypes.sizeof(counters)
            # GetCurrentProcess returns a borrowed pseudo-handle; do not close it.
            if not read(current(), ctypes.byref(counters), counters.cb):
                result['error_code'] = ctypes.get_last_error()
                return result
            peak, resident = counters.PeakWorkingSetSize, counters.WorkingSetSize
            if not 0 < resident <= peak:
                result['status'] = 'invalid_native_measurement'
                return result
            result.update(current_resident_bytes=resident, peak_resident_bytes=peak)
        else:
            peak = peak_rss_bytes()
            if type(peak) is not int or peak <= 0:
                return result
            result['peak_resident_bytes'] = peak
    except (OSError, AttributeError):
        return result
    result['status'] = 'available'
    return result


def checkout_revision() -> dict:
    """Read local provenance only; no fetch, credentials, paths or filenames."""
    prefix = ['git', '-c', 'core.fsmonitor=false', '-C', str(Path(__file__).resolve().parents[1])]
    try:
        revision = subprocess.run(prefix + ['rev-parse', '--verify', 'HEAD'],
                                  capture_output=True, text=True, timeout=3)
        dirty = subprocess.run(prefix + ['diff', '--quiet', '--no-ext-diff', 'HEAD', '--'],
                               capture_output=True, timeout=3)
        untracked = subprocess.run(prefix + ['ls-files', '--others', '--exclude-standard'],
                                   capture_output=True, timeout=3)
        sha = revision.stdout.strip()
        if (revision.returncode or not re.fullmatch('[0-9a-f]{40}', sha)
                or dirty.returncode not in (0, 1) or untracked.returncode):
            return dict(sha=None, tracked_changes=None, untracked_files=None)
        return dict(sha=sha, tracked_changes=bool(dirty.returncode),
                    untracked_files=bool(untracked.stdout.strip()))
    except (OSError, subprocess.TimeoutExpired):
        return dict(sha=None, tracked_changes=None, untracked_files=None)


def _synthetic_case(name: str) -> dict:
    xs = (70, 72, 74) if name == 'B' else (70, 50, 30, 30) if name == 'C' else (70, 50, 30)
    times = tuple(i*40_000_000 for i in range(len(xs)))
    closed = []

    def frames():
        try:
            for timestamp, x in zip(times, xs):
                frame = np.zeros((60, 100, 3), dtype=np.uint8)
                frame[20:30, x-5:x+5] = (255, 0, 0)
                yield timestamp, frame
            if name == 'F':
                raise OSError('synthetic source failure after candidate')
        finally:
            closed.append(True)

    def provider(ref, frame):
        if name == 'C' and ref.frame_index == 3:
            return None
        x = xs[ref.frame_index]
        return PlaneEvidence((x-5, 20, x-4.9, 21), (x+4.9, 20, x+5, 21), True, True, True)

    coefficients = nominal_strip_coefficients(
        ((10, 5), (90, 5), (90, 55), (10, 55)), 160, (0, 0, 100, 60),
    )
    result = evaluate_physical_pipeline(
        # Generated fixture of the video_position API, not an observed video clock.
        SessionClock('synthetic-preflight', 'synthetic-preflight', 'video_position',
                     'reported', 40_000_000), frames(), expected_ns=times,
        frame_shape=(60, 100, 3),
        geometry=dict(hue=(100, 130), saturation_min=80, value_min=40, min_area=30,
                      max_area=300, boundary_x=50, scale_px=100, padding_px=1),
        projection=PlaneProjection(coefficients, (0, 0, 100, 60), .25),
        calibration_verified=name != 'N', calibration_id='synthetic-calibration',
        scale_mm=100, provider=provider, margin=.08, max_gap_ns=80_000_000,
        max_crossing_ns=2_000_000_000, max_step_px=32, min_area_ratio=.75,
        close_reason='source_closed',
    )
    physical = result.physical
    expected_reason = dict(A='physical_candidate_offline', B='no_candidate',
                           C='evidence_incomplete', N='calibration_missing', F='source_failed')[name]
    passed = (physical.reason == expected_reason and physical.complete == (name != 'F')
              and (physical.candidate is not None) == (name == 'A') and closed == [True])
    return dict(case=name, passed=passed, reason=physical.reason, complete=physical.complete,
                candidate=physical.candidate is not None, observations=physical.observations,
                source_closed=closed == [True], max_frame_bytes=result.max_frame_bytes)


def run_preflight() -> dict:
    revision = checkout_revision()
    memory_before = process_memory()
    wall, cpu = perf_counter_ns(), process_time_ns()
    cases = [_synthetic_case(name) for name in ('A', 'B', 'C', 'N', 'F')]
    wall, cpu = perf_counter_ns()-wall, process_time_ns()-cpu
    memory_after = process_memory()
    return dict(
        kind='physical_host_synthetic_preflight', schema_version=1,
        source_kind='generated_arrays', observed_video_clock=False, revision=revision,
        environment=dict(os=platform.system(), release=platform.release(),
                         architecture=platform.machine(), python=platform.python_version(),
                         numpy=np.__version__, opencv=cv2.__version__,
                         opencv_threads=cv2.getNumThreads(), opencl=cv2.ocl.useOpenCL()),
        cases=cases, functional_checks_passed=all(row['passed'] for row in cases),
        scope='generated_geometry_and_offline_pipeline_only',
        wall_ns=wall, cpu_ns=cpu, memory_before=memory_before, memory_after=memory_after,
        peak_scope='process_lifetime_including_imports', energy_joules=None,
        physical_run_executed=False, scene_approved=False, full_producer_budget_validated=False,
        agreed_limits=dict(peak_resident_bytes=512*1024**2,
                           close_after_native_return_ns=2_000_000_000),
        missing=['approved_physical_evidence_provider', 'independent_calibration_and_footprint',
                 'independent_continuity_reference', 'full_producer_and_native_close_on_target',
                 'local_backend_console_integration_on_windows'],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, help='New local JSON path; never replaces a report')
    args = parser.parse_args(argv)
    try:
        # Refuse an existing destination before running even synthetic controls.
        if args.report is not None:
            with new_output(args.report) as destination:
                result = run_preflight()
                json.dump(result, destination, indent=2, allow_nan=False)
                destination.write('\n')
        else:
            result = run_preflight()
        print(json.dumps(result, allow_nan=False))
    except (OSError, ValueError):
        parser.exit(2, 'Host preflight failed; no completed report published\n')
    return int(not result['functional_checks_passed'] or
               result['memory_after']['status'] != 'available' or
               result['revision']['sha'] is None or result['revision']['tracked_changes'] is not False
               or result['revision']['untracked_files'] is not False) * 2


if __name__ == '__main__':
    raise SystemExit(main())
