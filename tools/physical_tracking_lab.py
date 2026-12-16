"""Visual-only offline lab joined to the existing conservative physical gate."""

import argparse
from collections.abc import Iterable
from dataclasses import asdict, dataclass
import json
from time import perf_counter_ns, process_time_ns

import numpy as np

from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile, VisualTrack
from sanvic.offline_physical_decision import PhysicalDecision, evaluate_physical_evidence_blocks_lab
from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_video_source import _distribution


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
