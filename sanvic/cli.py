import argparse
import json
import math
import platform
import time
import tracemalloc
from collections import deque
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
import cv2
import numpy as np
from . import __version__
from .engine import Engine, Settings
from .sources import open_source, validate_source
from .episodes import EpisodeSegmenter, EpisodeSettings, VisualEpisode
from .detection import DetectionSession, DetectionSettings, YoloXDetector
from .nanodet import NanoDetDetector
from .object_dataset import PredictionWriter, new_output, validate_session
from .object_evaluation import Box, ObjectBox, ObjectPrediction
from .cadence import BurstCadence, BurstSettings
from .resources import peak_rss_bytes
from .preview import ContourCache, PreviewCache, draw_overlay


def run(args: argparse.Namespace) -> None:
    """Publish complete outputs exclusively before reporting success on stdout."""
    with ExitStack() as publication:
        report = (
            publication.enter_context(new_output(Path(args.report)))
            if args.report
            else None
        )
        result = _run(args, publication)
        text = json.dumps(result, indent=2, allow_nan=False)
        if report is not None:
            report.write(text + "\n")
    print(text)


def _run(args: argparse.Namespace, publication: ExitStack) -> dict:
    validate_source(args.source, args.seconds)
    rss_before_run = peak_rss_bytes()
    if type(args.max_episodes) is not int or not 1 <= args.max_episodes <= 4096:
        raise ValueError("--max-episodes must be an integer between 1 and 4096")
    if not 1 <= args.max_object_frames <= 4096:
        raise ValueError("--max-object-frames must be between 1 and 4096")
    if not 1 <= args.opencv_threads <= 64:
        raise ValueError("--opencv-threads must be between 1 and 64")
    if not math.isfinite(args.detection_fps) or not 0 < args.detection_fps <= 60:
        raise ValueError("--detection-fps must be finite and in (0,60]")
    export_path: Path | None = args.objects_jsonl
    session_id: str | None = args.session_id
    model_path: Path | None = args.model
    if export_path is not None:
        if model_path is None or session_id is None:
            raise ValueError("--objects-jsonl requires --model and --session-id")
        validate_session(session_id)
        if args.report and export_path.resolve() == Path(args.report).resolve():
            raise ValueError(
                "Object export and metrics report must use different paths"
            )
    elif session_id is not None:
        raise ValueError("--session-id requires --objects-jsonl")
    if args.detection_burst and model_path is None:
        raise ValueError("--detection-burst requires --model")
    if args.detector != "yolox-s" and model_path is None:
        raise ValueError("--detector requires an explicit --model file")
    preview_contours = getattr(args, "preview_contours", False)
    if preview_contours and (not args.preview or model_path is None):
        raise ValueError("--preview-contours requires --preview and an explicit --model")
    preview = PreviewCache(args.preview_hold_seconds, args.max_detections)
    contour_profile = getattr(args, "preview_contour_profile", "standard")
    if contour_profile != "standard" and not preview_contours:
        raise ValueError("A visual contour profile requires --preview-contours")
    contour_cache = (
        (ContourCache() if contour_profile == "standard" else ContourCache(profile=contour_profile))
        if preview_contours else None
    )
    engine = Engine(
        Settings(
            idle_fps=args.idle_fps,
            active_fps=args.active_fps,
            buffer_bytes=args.buffer_mib * 1024 * 1024,
            compensate_illumination=args.compensate_lighting,
            max_gap_seconds=args.motion_max_gap,
        )
    )
    detection_settings = DetectionSettings(
        score_threshold=args.detection_threshold, max_detections=args.max_detections
    )
    burst = (
        BurstCadence(
            BurstSettings(
                baseline_fps=args.detection_fps,
                motion_threshold=engine.cfg.motion_threshold,
                max_gap_seconds=args.motion_max_gap
                if args.motion_max_gap is not None
                else 1,
            )
        )
        if args.detection_burst
        else None
    )
    effective_fps = burst.settings.peak_fps if burst is not None else args.detection_fps
    policy = (
        {"kind": "motion_burst", "settings": asdict(burst.settings)}
        if burst is not None
        else {
            "kind": "fixed_selected_frames",
            "settings": {"baseline_fps": args.detection_fps, "peak_fps": effective_fps},
        }
    )
    # Reserve both destinations before the native model parser or capture. The
    # shared publication stack still keeps them provisional through serialization.
    output = (
        publication.enter_context(new_output(export_path))
        if export_path is not None
        else None
    )
    cv2.setNumThreads(args.opencv_threads)
    cv2.ocl.setUseOpenCL(False)
    objects = (
        DetectionSession(
            (YoloXDetector if args.detector == "yolox-s" else NanoDetDetector)(
                model_path, detection_settings
            ),
            args.max_object_frames,
            effective_fps,
        )
        if model_path is not None
        else None
    )
    segmenter = EpisodeSegmenter(
        EpisodeSettings(
            motion_threshold=engine.cfg.motion_threshold,
            quiet_seconds=engine.cfg.hold_seconds,
            max_gap_seconds=args.motion_max_gap
            if args.motion_max_gap is not None
            else 1,
        )
    )
    episodes: deque[VisualEpisode] = deque(maxlen=args.max_episodes)
    completed_episodes = 0
    exporter = None
    owns_trace = not tracemalloc.is_tracing()
    if owns_trace:
        tracemalloc.start()
    start = time.perf_counter()
    cpu = time.process_time()
    processing_succeeded = False
    peak_input_frame_bytes = 0
    processing_total = processing_max = 0.0
    try:
        with ExitStack() as stack:
            if output is not None:
                if session_id is None or objects is None:
                    raise RuntimeError("Object export requires a session ID and an active detector")
                exporter = PredictionWriter(
                    output,
                    session_id,
                    {
                        "model": objects.detector.metadata(),
                        "engine": asdict(engine.cfg),
                        "max_inference_fps": effective_fps,
                        "inference_policy": policy,
                        "frame_index_basis": "zero_based_decoded_frame",
                    },
                    score_floor=detection_settings.score_threshold,
                )
            source = stack.enter_context(open_source(args.source, args.seconds))
            source_kind = source.kind
            for t, frame in source.frames:
                frame_start = time.perf_counter()
                status = engine.process(frame, t)
                peak_input_frame_bytes = max(peak_input_frame_bytes, frame.nbytes)
                admit = (
                    burst.allow(t, status["motion"], status["sampled"])
                    if burst is not None
                    else status["sampled"]
                )
                detections = (
                    objects.observe(frame, t) if objects is not None and admit else None
                )
                if exporter is not None and detections is not None:
                    height, width = frame.shape[:2]
                    normalized = tuple(
                        ObjectPrediction(
                            ObjectBox(
                                d.class_id,
                                Box(
                                    d.box_xyxy[0] / width,
                                    d.box_xyxy[1] / height,
                                    d.box_xyxy[2] / width,
                                    d.box_xyxy[3] / height,
                                ),
                            ),
                            d.score,
                        )
                        for d in detections
                    )
                    exporter.write(engine.frames - 1, normalized)
                episode = segmenter.update(t, status["motion"])
                if episode is not None:
                    episodes.append(episode)
                    completed_episodes += 1
                stop_preview = False
                if args.preview:
                    view = frame.copy()
                    overlay = preview.observe(
                        detections, frame.shape[:2], t, time.monotonic(),
                        reset=status["observation_gap"],
                    )
                    if preview_contours:
                        draw_overlay(view, overlay, contours=True, contour_cache=contour_cache)
                    else:
                        draw_overlay(view, overlay)
                    cv2.putText(
                        view,
                        f"SANVIC | {'ACTIVE' if status['active'] else 'IDLE'} | {status['buffer_bytes'] / 1024:.0f} KiB",
                        (8, 28),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.65,
                        (0, 255, 0),
                        2,
                    )
                    cv2.imshow("Sanvic local experiment", view)
                    stop_preview = cv2.waitKey(1) & 255 == ord("q")
                    del view
                frame_elapsed = time.perf_counter() - frame_start
                processing_total += frame_elapsed
                processing_max = max(processing_max, frame_elapsed)
                del frame
                if stop_preview:
                    break
            if engine.frames == 0:
                raise RuntimeError("No frames received")
            if exporter is not None:
                exporter.finish()
            if output is not None:
                # Include buffered export writes in processing time; publication
                # still waits for the complete, serializable metrics result.
                output.flush()
        processing_succeeded = True
    finally:
        try:
            if args.preview:
                cv2.destroyAllWindows()
        except cv2.error:
            # A headless/native teardown error must not hide a processing error.
            # With no earlier failure it still aborts publication and is reported.
            if processing_succeeded:
                raise
        finally:
            _, peak = tracemalloc.get_traced_memory()
            if owns_trace:
                tracemalloc.stop()
    episode = segmenter.finish()
    if episode is not None:
        episodes.append(episode)
        completed_episodes += 1
    elapsed = time.perf_counter() - start
    if burst is not None and (objects is None or burst.admissions != objects.frames_inferred):
        raise RuntimeError("Cadence admission and inference counters disagree")
    threads_reported = cv2.getNumThreads()
    result = engine.stats() | {
        "object_export": {
            "enabled": exporter is not None,
            "records": exporter.records if exporter is not None else 0,
        },
        "source_kind": source_kind,
        "capture": asdict(source.diagnostics) if source.diagnostics is not None else None,
        "environment": {
            "sanvic": __version__,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "opencv": cv2.__version__,
            "os": platform.system(),
            "architecture": platform.machine(),
            "opencv_threads_requested": args.opencv_threads,
            "opencv_threads_reported": threads_reported,
            "opencv_threads": threads_reported,
            "opencl": cv2.ocl.useOpenCL(),
        },
        "engine_settings": asdict(engine.cfg),
        "idle_fps": args.idle_fps,
        "active_fps": args.active_fps,
        "buffer_limit_bytes": engine.cfg.buffer_bytes,
        "wall_seconds": round(elapsed, 4),
        "cpu_seconds": round(time.process_time() - cpu, 4),
        "python_peak_traced_bytes": peak,
        "python_trace_scope": "run" if owns_trace else "caller_trace",
        "resources": {
            "process_peak_rss_bytes_before_run": rss_before_run,
            "process_peak_rss_bytes": peak_rss_bytes(),
            "peak_input_frame_bytes": peak_input_frame_bytes,
            "frame_processing_mean_wall_seconds": processing_total / engine.frames,
            "frame_processing_max_wall_seconds": processing_max,
        },
        "throughput_input_fps": round(engine.frames / max(elapsed, 1e-9), 2),
        "visual_activity": {
            "schema_version": 1,
            "observation": "visual_change",
            "classification": None,
            "settings": asdict(segmenter.settings),
            "completed_episodes": completed_episodes,
            "retained_episodes": len(episodes),
            "evicted_episodes": completed_episodes - len(episodes),
            "episodes": [asdict(item) for item in episodes],
        },
        "object_detection": objects.summary()
        if objects is not None
        else {"enabled": False},
        "inference_policy": burst.summary()
        if burst is not None
        else (policy if objects is not None else {"kind": "disabled"}),
    }
    return result


def main():
    p = argparse.ArgumentParser(description="Sanvic | local experimental video engine")
    p.add_argument(
        "--source",
        default="synthetic",
        help="synthetic, synthetic_stop_sign, synthetic_object_{background,brief,moving,static}, webcam or local video",
    )
    p.add_argument("--seconds", type=float, default=24)
    p.add_argument("--idle-fps", type=float, default=2)
    p.add_argument("--active-fps", type=float, default=10)
    p.add_argument("--buffer-mib", type=int, default=8)
    p.add_argument(
        "--compensate-lighting",
        action="store_true",
        help="Experimental sampled-median global brightness compensation",
    )
    p.add_argument(
        "--motion-max-gap",
        type=float,
        help="Optional gap in seconds before resetting visual comparison (0,3600]",
    )
    p.add_argument(
        "--max-episodes",
        type=int,
        default=128,
        help="Maximum completed visual-change episodes retained in the report (1-4096)",
    )
    p.add_argument(
        "--model",
        type=Path,
        help="Optional approved local ONNX model, verified by SHA-256; no downloads",
    )
    p.add_argument(
        "--detector",
        choices=("yolox-s", "nanodet"),
        default="yolox-s",
        help="Explicit local model contract; default yolox-s, never downloads",
    )
    p.add_argument(
        "--detection-threshold",
        type=float,
        default=0.4,
        help="Uncalibrated object-score threshold (0,1]",
    )
    p.add_argument(
        "--max-detections",
        type=int,
        default=50,
        help="Maximum objects returned per inferred frame (1-300)",
    )
    p.add_argument(
        "--max-object-frames",
        type=int,
        default=64,
        help="Maximum inferred frames retained as metadata (1-4096)",
    )
    p.add_argument(
        "--opencv-threads",
        type=int,
        default=1,
        help="OpenCV worker threads (1-64); default 1 for bounded CPU parallelism",
    )
    p.add_argument(
        "--detection-fps",
        type=float,
        default=1,
        help="Maximum neural inference FPS on selected frames (0,60]; default 1",
    )
    p.add_argument(
        "--objects-jsonl",
        type=Path,
        help="Optional complete inference export to a NEW local JSONL file",
    )
    p.add_argument(
        "--detection-burst",
        action="store_true",
        help="Opt-in motion-onset bursts: shared 2-token budget, 5 FPS peak, 0.4 s window, 2 s cooldown; requires a model and baseline <=5 FPS",
    )
    p.add_argument(
        "--session-id", help="Pseudonymous recording ID required for JSONL export"
    )
    p.add_argument("--preview", action="store_true")
    p.add_argument(
        "--preview-contours", action="store_true",
        help="Experimental visual-only approximate foreground contours; requires preview and model",
    )
    p.add_argument(
        "--preview-contour-profile", choices=("standard", "fast", "balanced"), default="standard",
        help="Visual-only contour budget: standard 96 px/4, fast 64 px/2, balanced person 96 px/2; requires --preview-contours",
    )
    p.add_argument(
        "--preview-hold-seconds", type=float, default=1.5,
        help="Hold last inference boxes for preview only (0-5 s); 0 disables holding",
    )
    p.add_argument(
        "--report", help="Optional local JSON metrics file; never contains images"
    )
    try:
        run(p.parse_args())
    except (ValueError, RuntimeError, OSError, cv2.error) as exc:
        p.exit(1, f"Sanvic: {exc}\n")


if __name__ == "__main__":
    main()
