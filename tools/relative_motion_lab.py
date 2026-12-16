"""Opt-in local video laboratory; no capture, uploads, alerts or training."""
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import hashlib
import json
from math import hypot
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import cv2

from sanvic.detection import YoloXDetector
from sanvic.images import bgr_frame_size
from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trial,
)
from sanvic.offline_action_time import ActionTimeSegmenter, ActionTimeSettings
from sanvic.offline_relative_motion import MotionSettings, RelativeMotion
from sanvic.resources import peak_rss_bytes
from sanvic.temporal import Interval, MAX_NS, ObservationRef
from tools.physical_video_source import MAX_FRAME_BYTES, PhysicalVideoSource

MAX_MANIFEST_BYTES = 65536
MAX_VIDEO_BYTES = 64 * 1024**2


def _keys(value, keys):
    if type(value) is not dict or set(value) != set(keys.split()):
        raise ValueError('manifest_fields')
    return value


def _list(value, size=None):
    if type(value) is not list or (size is not None and len(value) != size):
        raise ValueError('manifest_list')
    return value


def _ns(value):
    if type(value) is not int or not 0 <= value <= MAX_NS:
        raise ValueError('manifest_time')
    return value


def _spans(value):
    return tuple(Interval(*_list(row, 2)) for row in _list(value))


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate_manifest_key')
        value[key] = item
    return value


@dataclass(frozen=True, slots=True)
class LabPlan:
    digest: str
    timestamps: tuple[int, ...]
    shape: tuple[int, int, int]
    valid: tuple[bool, ...]
    errors_px: tuple[float | None, ...]
    motion: MotionSettings
    temporal: ActionTimeSettings
    trial: ActionTrial
    transition_gap_ns: int


def read_plan(path: Path) -> LabPlan:
    """Validate the frozen independent reference and profile before inference."""
    with path.open('rb') as stream:
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError('manifest_size')
    value = _keys(json.loads(raw, object_pairs_hook=_unique),
                  'video_sha256 timestamps_ns frame_shape scene_valid center_error_px '
                  'motion temporal duration_ns reviewed observed reference transition_gap_ns')
    digest = value['video_sha256']
    if type(digest) is not str or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('manifest_digest')
    times = tuple(_ns(t) for t in _list(value['timestamps_ns']))
    if not 1 <= len(times) <= 256 or times[0] != 0 or any(a >= b for a,b in zip(times,times[1:])):
        raise ValueError('manifest_schedule')
    shape = tuple(_list(value['frame_shape'], 3))
    if (any(type(x) is not int for x in shape) or min(shape[:2]) < 3 or shape[2] != 3
            or shape[0]*shape[1]*3 > MAX_FRAME_BYTES or max(shape[:2]) > 16384):
        raise ValueError('manifest_shape')
    valid = tuple(_list(value['scene_valid'], len(times)))
    errors = tuple(_list(value['center_error_px'], len(times)))
    if (any(type(x) is not bool for x in valid)
            or any(x is not None and (type(x) not in (int,float) or not 0 <= x <= hypot(*shape[:2]))
                   for x in errors)):
        raise ValueError('manifest_support')
    motion = MotionSettings(**_keys(value['motion'],
        'first_class second_class min_score max_gap_ns change_per_second'))
    temporal = ActionTimeSettings(3, **_keys(value['temporal'],
        'min_score min_margin min_span_ns min_observations max_gap_ns'))
    if temporal.max_gap_ns > motion.max_gap_ns:
        raise ValueError('manifest_gap')
    duration = _ns(value['duration_ns'])
    if duration <= times[-1]:
        raise ValueError('manifest_duration')
    refs = []
    for row in _list(value['reference']):
        label, start, end = _list(row, 3)
        if type(label) is not int or not 0 <= label < 3:
            raise ValueError('manifest_label')
        refs.append(ReferenceAction(label, Interval(start, end)))
    trial = ActionTrial('local', 'local', duration, _spans(value['reviewed']),
                        _spans(value['observed']), tuple(refs), ())
    return LabPlan(digest, times, shape, valid, errors, motion, temporal, trial,
                   _ns(value['transition_gap_ns']))


def verify_video(path: Path, expected: str) -> None:
    if not path.is_file():
        raise ValueError('video_file')
    digest = hashlib.sha256()
    count = 0
    with path.open('rb') as stream:
        while chunk := stream.read(1024**2):
            count += len(chunk)
            if count > MAX_VIDEO_BYTES:
                raise ValueError('video_size')
            digest.update(chunk)
    if not count or digest.hexdigest() != expected:
        raise ValueError('video_digest')


def _timed(timing, stage, operation):
    wall, cpu = perf_counter_ns(), process_time_ns()
    try:
        return operation()
    finally:
        row = timing.setdefault(stage, dict(calls=0, wall_ns=0, cpu_ns=0))
        row['calls'] += 1
        row['wall_ns'] += perf_counter_ns()-wall
        row['cpu_ns'] += process_time_ns()-cpu


def _metrics(counts):
    return dict(asdict(counts), precision=counts.precision, recall=counts.recall,
                f1=counts.f1, precision_lower=counts.precision_lower,
                p95_late_ns=counts.late_quantile_ns(95, include_missed=True))


def run_lab(plan: LabPlan, source, detector) -> dict:
    """Consume one complete declared schedule; never score incomplete decoding.

    Source owns its capture; detector may be a test double. No model provenance
    is claimed here. Coverage and references are supplied independently.
    """
    motion, segment = RelativeMotion(plan.motion), ActionTimeSegmenter(plan.temporal)
    timing, reasons, runs = {}, Counter(), []
    count = confirmations = 0
    with source as frames:
        for timestamp, frame in frames:
            if (count >= len(plan.timestamps) or timestamp != plan.timestamps[count]
                    or frame.shape != plan.shape):
                raise ValueError('unexpected_schedule')
            h,w = bgr_frame_size(frame)
            ref = ObservationRef('local', timestamp, count)
            valid, error = plan.valid[count], plan.errors_px[count]
            detections = (_timed(timing, 'inference', lambda frame=frame: detector.detect(frame))
                          if valid and error is not None else None)
            evidence = _timed(timing, 'geometry', lambda detections=detections: motion.update(
                ref, detections, width=w, height=h, scene_valid=valid, center_error_px=error))
            update = _timed(timing, 'segment', lambda: segment.update(ref, evidence.scores))
            reasons[evidence.reason] += 1
            confirmations += int(update.confirmed is not None)
            if update.completed is not None:
                runs.append(update.completed)
            count += 1
            del frame, detections
    source_report = source.report()
    if (count != len(plan.timestamps) or source_report.get('schedule_complete') is not True
            or source_report.get('source_closed') is not True):
        raise ValueError('incomplete_schedule')
    final = _timed(timing, 'segment', segment.finish)
    if final is not None:
        runs.append(final)
    if len(runs) != confirmations:
        raise RuntimeError('confirmation_count')
    predictions = tuple(PredictedAction(run.action.label,
        Interval(run.action.first.timestamp_ns, run.last.timestamp_ns),
        run.action.confirmation.timestamp_ns) for run in runs)
    t = plan.trial
    trial = ActionTrial(t.session, t.group, t.duration_ns, t.reviewed, t.observed, t.reference, predictions)
    report = _timed(timing, 'evaluation', lambda: evaluate_action_trial(
        trial, max_transition_gap_ns=plan.transition_gap_ns))
    return dict(frames=count, confirmations=confirmations, reasons=dict(sorted(reasons.items())),
                source=source_report, stages=timing, counts=_metrics(report.counts),
                transitions=_metrics(report.transitions), by_class={k:_metrics(v) for k,v in report.by_class.items()},
                scheduled_ns=report.scheduled_ns, reviewed_ns=report.reviewed_ns,
                observed_ns=report.observed_ns, reviewed_observed_ns=report.reviewed_observed_ns,
                observed_coverage=report.observed_coverage, reviewed_coverage=report.reviewed_coverage,
                false_confirmations_per_reviewed_hour=report.false_confirmations_per_reviewed_hour)


def run_video(video: Path, model: Path, manifest: Path) -> dict:
    """Standalone local execution with the existing hash-checking YOLOX adapter."""
    wall, cpu = perf_counter_ns(), process_time_ns()
    timing = {}
    plan = _timed(timing, 'manifest', lambda: read_plan(manifest))
    _timed(timing, 'verify_video', lambda: verify_video(video, plan.digest))
    detector = _timed(timing, 'model_load', lambda: YoloXDetector(model))
    source = PhysicalVideoSource(video, plan.timestamps, plan.shape)
    report = run_lab(plan, source, detector)
    # Check again for ordinary local file changes; not an adversarial TOCTOU guarantee.
    _timed(timing, 'verify_video', lambda: verify_video(video, plan.digest))
    report.update(model=detector.metadata(), preparation=timing, wall_ns=perf_counter_ns()-wall,
                  cpu_ns=process_time_ns()-cpu, peak_rss_bytes=peak_rss_bytes())
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--authorized-nonpersonal', action='store_true', required=True)
    args = parser.parse_args(argv)
    try:
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        report = run_video(args.video, args.model, args.manifest)
        print(json.dumps(report, allow_nan=False, sort_keys=True))
    except (OSError, ValueError, RuntimeError, TypeError, cv2.error, OverflowError) as error:
        # Do not echo private paths, raw frame data or untrusted manifest fields.
        print(json.dumps({'status':'failed','error_type':type(error).__name__}))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
