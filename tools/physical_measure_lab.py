"""One-pass offline composition for trusted inputs. No CLI, camera or wire event."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from time import get_clock_info, perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic.offline_physical_pipeline import (
    PhysicalPipelineResult, PlaneEvidence, _run_pipeline, evaluate_physical_pipeline,
)
from sanvic.offline_plane_projection import PlaneProjection
from sanvic.offline_projection_certificate import (
    ProjectionErrorCertificate, coefficient_error_certificate,
)
from sanvic.offline_strip_calibration import calibrate_strip
from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_host_preflight import process_memory
from tools.physical_video_source import PhysicalVideoSource


class _Ledger:
    """Charge each interval to the innermost active stage, including on unwind."""

    def __init__(self) -> None:
        self.active = 'residual'
        self.totals = {name: dict(wall_ns=0, cpu_ns=0, calls=0) for name in (
            'residual', 'prepare', 'open', 'source', 'provider', 'projection',
            'diagnostic', 'decision', 'close')}
        self.start = self.last = perf_counter_ns(), process_time_ns()

    def switch(self, name: str) -> None:
        now = perf_counter_ns(), process_time_ns()
        row = self.totals[self.active]
        row['wall_ns'] += now[0] - self.last[0]
        row['cpu_ns'] += now[1] - self.last[1]
        self.last, self.active = now, name

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        parent = self.active
        self.switch(name)
        self.totals[name]['calls'] += 1
        try:
            yield
        finally:
            self.switch(parent)


class _MeasuredSource(PhysicalVideoSource):
    """Observe #262 without changing its read, PTS, tail or release policy."""

    ledger: _Ledger
    last_native_ns: int | None = None
    last_before_close_ns: int | None = None

    def _time(self, name, action):
        def observe():
            try:
                return action()
            finally:
                self.last_native_ns = perf_counter_ns()
                if name not in ('release', 'closed_check'):
                    self.last_before_close_ns = self.last_native_ns
        return super()._time(name, observe)

    def __next__(self):
        with self.ledger.stage('source'):
            return super().__next__()

    def close(self):
        if self._cap is None:
            return
        with self.ledger.stage('close'):
            super().close()


@dataclass(frozen=True, slots=True)
class LabReport:
    result: PhysicalPipelineResult | None
    failure: str | None
    source: dict | None
    coefficient_error_mm: float | None
    certificate: ProjectionErrorCertificate | None
    timing: dict
    memory: dict
    threads: int
    opencl: bool


def measure_physical(
    path: Path, clock: SessionClock, *, expected_ns: tuple[int, ...],
    frame_shape: tuple[int, int, int], geometry: dict, calibration: dict,
    calibration_verified: bool, calibration_id: str | None, scale_mm: float | None,
    provider: Callable[[ObservationRef, np.ndarray], PlaneEvidence | None],
    margin: float, max_gap_ns: int, max_crossing_ns: int, max_step_px: float,
    min_area_ratio: float, close_reason: str, instrument: bool,
) -> LabReport:
    """Run one trusted laboratory profile, with or without exclusive breakdown.

    Use a fresh process. The caller must attest calibration independently and
    supply a borrowed-frame prediction function, never evaluation labels. The
    coefficient certificate is diagnostic only. External setup of a model or
    provider is outside this window. No physical acceptance is inferred.
    """
    if type(instrument) is not bool:
        raise ValueError('Expected boolean instrument flag')
    ledger = _Ledger()
    stage = ledger.stage if instrument else nullcontext
    stream = result = certificate = bound = failure = None
    try:
        with stage('prepare'):
            if type(calibration) is not dict:
                raise ValueError('Invalid strip profile')
            fitted = calibrate_strip(**calibration)
            bound = fitted.coefficient_error_mm
            certificate = coefficient_error_certificate(
                fitted.coefficients, fitted.coefficient_errors, fitted.domain)
            projection = PlaneProjection(fitted.coefficients, fitted.domain, fitted.error_mm)
            if instrument:
                stream = _MeasuredSource(path, expected_ns, frame_shape)
                stream.ledger = ledger
            else:
                stream = PhysicalVideoSource(path, expected_ns, frame_shape)
            profile = dict(
                expected_ns=expected_ns, frame_shape=frame_shape, geometry=geometry,
                projection=projection, calibration_verified=calibration_verified,
                calibration_id=calibration_id, scale_mm=scale_mm, provider=provider,
                margin=margin, max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns,
                max_step_px=max_step_px, min_area_ratio=min_area_ratio, close_reason=close_reason,
            )
        with ExitStack() as stack:
            with stage('open'):
                stack.enter_context(stream)
            if instrument:
                result = _run_pipeline(clock, stream, stage=stage, **profile)
            else:
                result = evaluate_physical_pipeline(clock, stream, **profile)
    except Exception as error:
        # Never retain paths, arbitrary provider messages or tracebacks.
        result = None
        failure = type(error).__name__
    ledger.switch('residual')
    wall, cpu = (a-b for a, b in zip(ledger.last, ledger.start, strict=True))
    last = stream.last_native_ns if isinstance(stream, _MeasuredSource) else None
    before_close = stream.last_before_close_ns if isinstance(stream, _MeasuredSource) else None
    timing = dict(wall_ns=wall, cpu_ns=cpu, cpu_resolution_s=get_clock_info('process_time').resolution,
                  exclusive=ledger.totals if instrument else None,
                  through_close_ns=None if before_close is None else ledger.last[0]-before_close,
                  after_last_source_call_ns=None if last is None else ledger.last[0]-last)
    return LabReport(result, failure, stream.report() if stream is not None else None,
                     bound, certificate, timing, process_memory(), cv2.getNumThreads(),
                     cv2.ocl.useOpenCL())
