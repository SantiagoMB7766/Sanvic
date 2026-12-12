"""Bounded offline composition of image diagnostics and physical evidence.

No capture, persistence, synthetic projection or HTTP. The evidence provider
is a trusted prediction component; evaluation annotations are never input.
"""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

import numpy as np

from .offline_physical_decision import (
    PhysicalDecision, PhysicalObservation, evaluate_physical_evidence,
)
from .offline_physical_replay import ReplayReport, replay_image_geometry
from .offline_plane_projection import PlaneProjection, Rect
from .temporal import ObservationRef, SessionClock


@dataclass(frozen=True, slots=True)
class PlaneEvidence:
    """Localized physical extrema and separate positive evidence claims.

    Regions must bound actual extrema on the support plane, independently
    of evaluation labels. A silhouette or a color match cannot attest them.
    """

    lower: Rect
    upper: Rect
    support_verified: bool
    footprint_verified: bool
    continuous: bool

    def __post_init__(self) -> None:
        if any(type(v) is not bool for v in (
            self.support_verified, self.footprint_verified, self.continuous,
        )):
            raise ValueError('Invalid physical evidence claims')


@dataclass(frozen=True, slots=True)
class PhysicalPipelineResult:
    image: ReplayReport | None
    physical: PhysicalDecision
    max_frame_bytes: int


def evaluate_physical_pipeline(
    clock: SessionClock, frames: Iterable[tuple[int, np.ndarray]], *,
    expected_ns: tuple[int, ...], frame_shape: tuple[int, int, int],
    geometry: dict, projection: PlaneProjection | None,
    calibration_verified: bool, calibration_id: str | None,
    scale_mm: float | None,
    provider: Callable[[ObservationRef, np.ndarray], PlaneEvidence | None],
    margin: float, max_gap_ns: int, max_crossing_ns: int,
    max_step_px: float, min_area_ratio: float, close_reason: str,
) -> PhysicalPipelineResult:
    """Decode elsewhere, consume once, retain at most 256 metadata rows.

    Image hypotheses are diagnostic only. Physical predictions require an
    independently corroborated calibration/error bound and provider. Nominal
    strip coefficients alone leave calibration_verified=False. The provider
    receives a borrowed read-only view; it must not retain frames. This API
    trusts the provider's attestations and does not authenticate evidence.

    A source failure, unexpected tail, provider failure, cleanup failure or
    uncertain physical observation withholds the entire session candidate,
    including one found earlier. Declared source_closed is not certified EOF.
    No frames, model, references or serialized wire events are retained.
    """
    return _run_pipeline(
        clock, frames, expected_ns=expected_ns, frame_shape=frame_shape,
        geometry=geometry, projection=projection, calibration_verified=calibration_verified,
        calibration_id=calibration_id, scale_mm=scale_mm, provider=provider,
        margin=margin, max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns,
        max_step_px=max_step_px, min_area_ratio=min_area_ratio, close_reason=close_reason,
        stage=nullcontext,
    )


def _run_pipeline(
    clock: SessionClock, frames: Iterable[tuple[int, np.ndarray]], *,
    expected_ns: tuple[int, ...], frame_shape: tuple[int, int, int],
    geometry: dict, projection: PlaneProjection | None,
    calibration_verified: bool, calibration_id: str | None,
    scale_mm: float | None,
    provider: Callable[[ObservationRef, np.ndarray], PlaneEvidence | None],
    margin: float, max_gap_ns: int, max_crossing_ns: int,
    max_step_px: float, min_area_ratio: float, close_reason: str,
    stage: Callable[[str], AbstractContextManager],
) -> PhysicalPipelineResult:
    # Private, synchronous lab hook. Never hold a stage across a yield.
    if (type(frame_shape) is not tuple or len(frame_shape) != 3
            or any(type(v) is not int for v in frame_shape)
            or min(frame_shape[:2]) < 3 or frame_shape[2] != 3
            or frame_shape[0]*frame_shape[1]*3 > 2_764_800
            or type(calibration_verified) is not bool or not callable(provider)
            or (projection is not None and type(projection) is not PlaneProjection)
            or (calibration_verified and (projection is None or calibration_id is None
                                          or scale_mm is None))
            or type(geometry) is not dict):
        raise ValueError('Invalid physical pipeline profile')
    # Snapshot diagnostic parameters; a provider cannot mutate this session's
    # geometry through the caller's dict. No changes to caller/global settings.
    frozen_geometry = dict(geometry)
    physical_rows: list[PhysicalObservation] = []
    image = None
    max_frame_bytes = 0

    def tapped_frames():
        nonlocal max_frame_bytes
        source = iter(frames)
        primary = None
        try:
            for timestamp, frame in source:
                i = len(physical_rows)
                if i == len(expected_ns):
                    raise ValueError('Unexpected source tail')
                if (type(timestamp) is not int or timestamp != expected_ns[i]
                        or type(frame) is not np.ndarray or frame.dtype != np.uint8
                        or frame.shape != frame_shape):
                    raise ValueError('Source profile mismatch')
                max_frame_bytes = max(max_frame_bytes, frame.nbytes)
                ref = ObservationRef(clock.session_id, timestamp, i)
                borrowed = frame.view()
                borrowed.flags.writeable = False
                with stage('provider'):
                    evidence = provider(ref, borrowed)
                if evidence is not None and type(evidence) is not PlaneEvidence:
                    raise ValueError('Invalid evidence provider result')
                footprint = None
                if calibration_verified and evidence is not None and evidence.footprint_verified:
                    with stage('projection'):
                        footprint = projection.footprint_from_extrema(evidence.lower, evidence.upper)
                physical_rows.append(PhysicalObservation(
                    ref, footprint,
                    evidence.support_verified if evidence is not None else False,
                    evidence.continuous if evidence is not None else False,
                    evidence.footprint_verified if evidence is not None else False,
                ))
                yield timestamp, borrowed
                del frame, borrowed, evidence
        except (KeyboardInterrupt, SystemExit, GeneratorExit) as error:
            # A diagnostic interruption closes this suspended generator
            # with GeneratorExit while unwinding the original exception.
            primary = error.__context__ if isinstance(error, GeneratorExit) else error
            raise
        finally:
            close = getattr(source, 'close', None)
            if close is not None:
                try:
                    close()
                except Exception as cleanup:
                    if isinstance(primary, (KeyboardInterrupt, SystemExit)):
                        raise primary from cleanup
                    raise

    def observations():
        nonlocal image
        with stage('diagnostic'):
            image = replay_image_geometry(
                tapped_frames(), expected_ns=expected_ns, geometry=frozen_geometry,
                margin=margin, max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns,
                max_step_px=max_step_px, min_area_ratio=min_area_ratio,
            )
        yield from physical_rows
        if not image.complete:
            raise ValueError('Incomplete image source')

    with stage('decision'):
        physical = evaluate_physical_evidence(
            clock, observations(), expected_ns=expected_ns,
            scale_mm=scale_mm if calibration_verified else None,
            calibration_id=calibration_id if calibration_verified else None,
            margin=margin, max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns,
            close_reason=close_reason,
        )
    return PhysicalPipelineResult(image, physical, max_frame_bytes)
