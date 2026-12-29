"""Visual-only offline lab joined to the existing conservative physical gate."""

import argparse
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
import json
from time import perf_counter_ns, process_time_ns

import numpy as np

from sanvic.detection import ObjectDetector
from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile, VisualTrack
from sanvic.offline_physical_decision import (
    _LONG_BLOCKS, PhysicalDecision, PhysicalObservation, _flatten_blocks_lab,
    evaluate_physical_evidence_blocks_lab, evaluate_physical_evidence_long_lab,
)
from sanvic.offline_physical_trial import PhysicalRun
from sanvic.offline_plane_projection import PlaneProjection, Rect
from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_video_source import _distribution
from tools.visual_crossing_lab import _checked_frames, _hybrid_step


@dataclass(frozen=True, slots=True)
class TrackingLabReport:
    physical: PhysicalDecision
    tracks: tuple[VisualTrack, ...]
    update_wall_ns: dict
    update_cpu_ns: dict


def run_tracking_lab(
    clock: SessionClock,
    frames: Iterable[tuple[ObservationRef, np.ndarray | None]], *,
    seed_box: tuple[int, int, int, int], expected_blocks: tuple[tuple[int, ...], ...],
    profile: TrackingProfile = TrackingProfile(), close_reason: str = 'source_closed',
) -> TrackingLabReport:
    """Consume once, close once, retain <=4096 metadata rows and no image history.

    The caller authenticates its local source, native PTS, EOF and permissions.
    No decoder or private-source admission is implemented here. All physical
    flags remain false regardless of the visual result. Runtime is untouched.
    Timings cover tracker updates only, not decode, closure or alert latency.
    """
    tracker = BottleTracker(clock.session_id, seed_box, profile=profile)
    rows, wall, cpu = [], [], []
    iterator = iter(frames)

    def observations():
        for ref, gray in iterator:
            if len(rows) == 4096:
                raise ValueError('Visual metadata limit exceeded')
            start_wall, start_cpu = perf_counter_ns(), process_time_ns()
            track = tracker.update(ref, gray)
            wall.append(perf_counter_ns()-start_wall)
            cpu.append(process_time_ns()-start_cpu)
            rows.append(track)
            yield track.physical_observation()

    try:
        decision = evaluate_physical_evidence_blocks_lab(
            clock, observations(), expected_blocks=expected_blocks, scale_mm=None,
            calibration_id=None, margin=.08, max_gap_ns=profile.max_gap_ns,
            max_crossing_ns=2_000_000_000, close_reason=close_reason,
        )
        return TrackingLabReport(decision, tuple(rows), _distribution(wall), _distribution(cpu))
    finally:
        tracker.close()
        close = getattr(iterator, 'close', None)
        if close is not None:
            close()



@dataclass(frozen=True, slots=True)
class ContactWitness:
    """Independent, native-pixel physical evidence for exactly one observation."""

    ref: ObservationRef
    regions: tuple[Rect, ...]
    support_verified: bool
    connected_projection_verified: bool
    continuity_verified: bool
    outer_region: Rect | None = None
    outer_verified: bool = False


def compose_contact_tracks_lab(
    clock: SessionClock, tracks: Iterable[VisualTrack], *,
    expected_blocks: tuple[tuple[int, ...], ...],
    provider: Callable[[VisualTrack], ContactWitness | None],
    projection: PlaneProjection | None, diameter_upper_mm: float | None,
    calibration_verified: bool, calibration_id: str | None,
    scale_mm: float | None, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str,
) -> PhysicalDecision:
    """Join verified contact regions to visual tracks and the existing T02 gate.

    Offline only. Provider claims require independent physical corroboration;
    visual scores, a fitted rim or the nominal outer diameter are insufficient.
    A visual loss/reacquisition vetoes continuity even with positive external
    claims. No reference labels are read here. In an unverified scene, the
    provider is not called, and every native row remains an abstention.
    """
    return _compose_contact_tracks_lab(
        clock, tracks, expected_blocks=expected_blocks, provider=provider,
        projection=projection, diameter_upper_mm=diameter_upper_mm,
        calibration_verified=calibration_verified, calibration_id=calibration_id,
        scale_mm=scale_mm, margin=margin, max_gap_ns=max_gap_ns,
        max_crossing_ns=max_crossing_ns, close_reason=close_reason, long_session=False,
    )


def stream_contact_lab(
    clock: SessionClock, frames: Iterable[tuple[ObservationRef, np.ndarray | None]], *,
    seed_box: tuple[int, int, int, int], expected_blocks: tuple[tuple[int, ...], ...],
    provider: Callable[[VisualTrack], ContactWitness | None],
    projection: PlaneProjection | None, diameter_upper_mm: float | None,
    calibration_verified: bool, calibration_id: str | None,
    scale_mm: float | None, margin: float, max_crossing_ns: int, close_reason: str,
    profile: TrackingProfile = TrackingProfile(),
) -> PhysicalDecision:
    """Track and check independent physical evidence in a single offline pass.

    No history of tracks or per-frame timings. The caller verifies admission,
    native clock, source closure, calibration and contact evidence separately.
    A provider must never derive physical support from the visual anchor.
    """
    source = iter(frames)

    def tracks():
        tracker = BottleTracker(clock.session_id, seed_box, profile=profile)
        try:
            for ref, gray in source:
                yield tracker.update(ref, gray)
        finally:
            tracker.close()

    try:
        return _compose_contact_tracks_lab(
            clock, tracks(), expected_blocks=expected_blocks, provider=provider,
            projection=projection, diameter_upper_mm=diameter_upper_mm,
            calibration_verified=calibration_verified, calibration_id=calibration_id,
            scale_mm=scale_mm, margin=margin, max_gap_ns=profile.max_gap_ns,
            max_crossing_ns=max_crossing_ns, close_reason=close_reason, long_session=True,
        )
    finally:
        close = getattr(source, 'close', None)
        if close is not None:
            close()


def _compose_contact_tracks_lab(
    clock: SessionClock, tracks: Iterable[VisualTrack], *,
    expected_blocks: tuple[tuple[int, ...], ...],
    provider: Callable[[VisualTrack], ContactWitness | None],
    projection: PlaneProjection | None, diameter_upper_mm: float | None,
    calibration_verified: bool, calibration_id: str | None,
    scale_mm: float | None, margin: float, max_gap_ns: int,
    max_crossing_ns: int, close_reason: str, long_session: bool,
) -> PhysicalDecision:
    if type(calibration_verified) is not bool or not callable(provider):
        raise ValueError('Invalid contact laboratory profile')
    if calibration_verified and (
        type(projection) is not PlaneProjection
        or (diameter_upper_mm is not None and (
            type(diameter_upper_mm) not in (int, float)
            or not 0 < diameter_upper_mm <= 1_000_000
        ))
        or type(scale_mm) not in (int, float)
        or not 0 < scale_mm <= 1_000_000
        or calibration_id is None
    ):
        raise ValueError('Missing verified contact projection profile')

    source = iter(tracks)

    def observations():
        # The existing gate preflights the entire schedule before requesting
        # this generator. Check bindings before invoking an external provider.
        schedule = _flatten_blocks_lab(expected_blocks, limit=_LONG_BLOCKS if long_session else 16)
        previous_segment = None
        for index, track in enumerate(source):
            if type(track) is not VisualTrack or type(track.ref) is not ObservationRef:
                raise ValueError('Invalid visual observation')
            if (index >= len(schedule) or track.ref.session_id != clock.session_id
                    or track.ref.frame_index != index
                    or track.ref.timestamp_ns != schedule[index]):
                yield track.physical_observation()
                return
            valid = (track.center is not None and track.corners is not None
                     and type(track.segment) is int and track.segment > 0)
            adjacent = valid and (
                index == 0
                or (previous_segment == track.segment and track.break_reason is None
                    and schedule[index] - schedule[index-1] <= max_gap_ns)
            )
            previous_segment = track.segment if valid else None
            if not calibration_verified or not valid or not adjacent:
                yield track.physical_observation()
                continue
            witness = provider(track)
            if witness is None:
                yield track.physical_observation()
                continue
            if (type(witness) is not ContactWitness or witness.ref != track.ref
                    or any(type(flag) is not bool for flag in (
                        witness.support_verified, witness.connected_projection_verified,
                        witness.continuity_verified, witness.outer_verified,
                    ))):
                raise ValueError('Unbound or invalid contact evidence')
            if not (witness.support_verified and witness.connected_projection_verified
                    and witness.continuity_verified):
                yield track.physical_observation()
                continue
            if witness.outer_verified:
                if witness.outer_region is None:
                    yield track.physical_observation()
                    continue
                footprint = projection.footprint_from_outer_region(
                    witness.outer_region, witness.regions,
                    diameter_upper_mm=diameter_upper_mm,
                )
            elif witness.outer_region is not None or diameter_upper_mm is None:
                yield track.physical_observation()
                continue
            else:
                footprint = projection.footprint_from_contact_witnesses(
                    witness.regions, diameter_upper_mm,
                )
            if (footprint is None or footprint.lo_min < -scale_mm
                    or footprint.hi_max > scale_mm):
                yield track.physical_observation()
                continue
            yield PhysicalObservation(track.ref, footprint, True, True, True)

    try:
        evaluate = evaluate_physical_evidence_long_lab if long_session else evaluate_physical_evidence_blocks_lab
        return evaluate(
            clock, observations(), expected_blocks=expected_blocks,
            scale_mm=scale_mm if calibration_verified else None,
            calibration_id=calibration_id if calibration_verified else None,
            margin=margin, max_gap_ns=max_gap_ns, max_crossing_ns=max_crossing_ns,
            close_reason=close_reason,
        )
    finally:
        close = getattr(source, 'close', None)
        if close is not None:
            close()


@dataclass(frozen=True, slots=True)
class HybridContactReport:
    run: PhysicalRun
    visual_reasons: dict[str, int]
    witness_requests: int
    missing_witnesses: int


def run_hybrid_contact_lab(
    clock: SessionClock, frames: Iterable[tuple[ObservationRef, np.ndarray | None]], *,
    expected_blocks: tuple[tuple[int, ...], ...], grid_size: tuple[int, int],
    seed_box: tuple[int, int, int, int], detector: ObjectDetector,
    provider: Callable[[VisualTrack], ContactWitness | None],
    projection: PlaneProjection | None, diameter_upper_mm: float | None,
    calibration_verified: bool, calibration_id: str | None, scale_mm: float | None,
    margin: float, max_crossing_ns: int, source_closed: Callable[[], bool],
    permitted: Callable[[], bool], profile: TrackingProfile = TrackingProfile(),
) -> HybridContactReport:
    """One offline BGR pass. No labels, implicit detector, media opening or publication.

    Caller owns the detector and authenticates the native grid, schedule,
    witnesses, permissions and EOF. A visual box never supplies a footprint.
    """
    if (type(grid_size) is not tuple or len(grid_size) != 2
            or any(type(n) is not int or not 24 <= n <= 4096 for n in grid_size)
            or grid_size[0] * grid_size[1] > 921_600
            or not all(callable(f) for f in (getattr(detector, 'detect', None),
                                            provider, source_closed, permitted))):
        raise ValueError('Invalid hybrid contact profile')
    schedule = _flatten_blocks_lab(expected_blocks)
    shape = grid_size[::-1]
    tracker = BottleTracker(clock.session_id, seed_box, profile=profile)
    reasons = Counter()
    requested = missing = 0

    def check():
        if permitted() is not True:
            raise PermissionError('Hybrid contact access withdrawn')

    def evidence(track):
        nonlocal requested, missing
        check()
        requested += 1
        witness = provider(track)
        check()
        missing += witness is None
        return witness

    def tracks():
        unseeded = False
        for index, ref, frame in _checked_frames(
                source, clock.session_id, schedule, (*shape, 3), bgr=True):
            check()
            if unseeded:
                track = VisualTrack(ref, None, None, None, 'unseeded')
                reason = track.reason
            else:
                track, reason = _hybrid_step(tracker, ref, frame, detector, shape)
                check()
                if index == 0 and track.center is None:
                    unseeded = True
            reasons[reason] += 1
            yield track
            check()

    source = None
    try:
        check()
        source = iter(frames)
        check()
        decision = compose_contact_tracks_lab(
            clock, tracks(), expected_blocks=expected_blocks, provider=evidence,
            projection=projection, diameter_upper_mm=diameter_upper_mm,
            calibration_verified=calibration_verified, calibration_id=calibration_id,
            scale_mm=scale_mm, margin=margin, max_gap_ns=profile.max_gap_ns,
            max_crossing_ns=max_crossing_ns, close_reason='source_closed',
        )
        check()
        if not decision.complete or source_closed() is not True:
            raise ValueError('Incomplete hybrid contact source or evidence failure')
    finally:
        tracker.close()
        close = getattr(source, 'close', None)
        if close is not None:
            close()
    check()
    return HybridContactReport(PhysicalRun(clock.session_id, schedule, decision),
                               dict(reasons), requested, missing)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic', action='store_true', required=True,
                        help='run a generated 277-frame clock; no media or models')
    parser.parse_args(argv)
    base = np.full((120, 180), 80, np.uint8)
    base[40:70, 50:90] = np.random.default_rng(16).integers(0, 256, (30, 40), np.uint8)
    times = tuple(i*40_000_000 for i in range(277))
    clock = SessionClock('lab', 'generated', 'video_position', 'reported', 40_000_000)
    frames = ((ObservationRef('generated', t, i), None if i == 270 else base)
              for i, t in enumerate(times))
    report = run_tracking_lab(clock, frames, seed_box=(50, 40, 90, 70),
                              expected_blocks=(times[:256], times[256:]))
    print(json.dumps(dict(physical=asdict(report.physical),
                          visual_hypotheses=sum(r.center is not None for r in report.tracks),
                          update_wall_ns=report.update_wall_ns, update_cpu_ns=report.update_cpu_ns)))
    return 0 if report.physical.complete and report.physical.candidate is None else 1


if __name__ == '__main__':
    raise SystemExit(main())
