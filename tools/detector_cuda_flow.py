"""Opt-in, single-stream synthetic CUDA replay. No media or production registration."""

import argparse
from array import array
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import ceil, isfinite
from pathlib import Path
import shutil
from statistics import mean, median
import subprocess
from tempfile import TemporaryFile
from time import perf_counter_ns as clock, process_time_ns, sleep

import numpy as np

CUDA = "CUDAExecutionProvider"
PERIOD = 40_000_000
MAX_SECONDS = 1800
BLOCK_FRAMES = 250
CHUNK_SECONDS = 120


def describe(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return dict(n=len(values), mean=mean(values), median=median(values),
                p95=ordered[ceil(.95*len(values))-1], maximum=ordered[-1])


def telemetry(lines):
    rows = []
    for line in lines:
        fields = line.strip().split(",")
        if len(fields) != 4:
            continue
        row = []
        for field in fields:
            try:
                value = float(field)
            except ValueError:
                value = None
            row.append(value if value is not None and isfinite(value) else None)
        rows.append(row)
    return dict(scope="device_0_not_process", nominal_period_s=1,
                columns=["used_MiB", "power_W", "utilization_pct", "temperature_C"],
                samples=rows)


@contextmanager
def monitor(result):
    executable = shutil.which("nvidia-smi")
    if not executable:
        result["gpu"] = None
        yield
        return
    with TemporaryFile() as output:
        command = [executable, "-i", "0", "-l", "1", "--format=csv,noheader,nounits",
                   "--query-gpu=memory.used,power.draw,utilization.gpu,temperature.gpu"]
        with subprocess.Popen(command, stdout=output, stderr=subprocess.DEVNULL) as proc:
            try:
                yield
            finally:
                stopped = proc.poll()
                if stopped is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                output.seek(0)
                result["gpu"] = telemetry(output.read().decode(errors="replace").splitlines())
                result["gpu"]["early_exit"] = stopped


class Device:
    """One owner. Synchronous completion before either GPU allocation is reused."""

    def __init__(self, ort, session):
        self.session = session
        self.binding = session.io_binding()
        source, = session.get_inputs()
        target, = session.get_outputs()
        alloc = ort.OrtValue.ortvalue_from_shape_and_type
        self.x = alloc([1, 3, 640, 640], np.float32, "cuda", 0)
        self.y = alloc([1, 8400, 85], np.float32, "cuda", 0)
        self.binding.bind_ortvalue_input(source.name, self.x)
        self.binding.bind_ortvalue_output(target.name, self.y)

    def forward(self, blob):
        if (blob.dtype != np.float32 or blob.shape != (1, 3, 640, 640)
                or not blob.flags.c_contiguous):
            raise ValueError("Invalid input for device buffer")
        start = clock()
        self.x.update_inplace(blob)
        self.binding.synchronize_inputs()
        sent = clock()
        self.session.run_with_iobinding(self.binding)
        self.binding.synchronize_outputs()
        ready = clock()
        output, = self.binding.copy_outputs_to_cpu()
        end = clock()
        return output, (sent-start, ready-sent, end-ready)


class SquareInput:
    """Single-owner host buffer for the fixed-size experimental replay."""

    def __init__(self):
        self.blob = np.empty((1, 3, 640, 640), dtype=np.float32)

    def prepare(self, frame):
        from sanvic.detection import prepare_input
        from sanvic.images import bgr_frame_size

        if bgr_frame_size(frame) != (640, 640):
            return prepare_input(frame)
        for channel in range(3):
            np.copyto(self.blob[0, channel], frame[:, :, 2-channel])
        return self.blob, (1.0, 1.0)


class Adapter:
    def __init__(self, device, settings):
        self.device, self.settings = device, settings
        self.last = None
        self.input = SquareInput()

    def metadata(self):
        return {"backend": "offline_cuda_fp32"}

    def detect(self, frame):
        from sanvic.detection import decode_output
        start = clock()
        blob, scales = self.input.prepare(frame)
        prepared = clock()
        out, phases = self.device.forward(blob)
        returned = clock()
        found = decode_output(out, frame.shape[:2], scales, self.settings)
        self.last = (prepared-start, *phases, clock()-returned)
        return found


def validate_seconds(seconds):
    if type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS:
        raise ValueError("Invalid replay duration")


def moving_frames(seconds):
    """Repeat complete synthetic phases with a single absolute clock."""
    from sanvic.synthetic import OBJECT_FPS, OBJECT_FRAMES, object_scene_frames

    validate_seconds(seconds)
    if (OBJECT_FPS != 25 or CHUNK_SECONDS*OBJECT_FPS % OBJECT_FRAMES
            or BLOCK_FRAMES % OBJECT_FRAMES):
        raise ValueError("Unexpected synthetic phase")
    for offset in range(0, seconds, CHUNK_SECONDS):
        length = min(CHUNK_SECONDS, seconds-offset)
        count = 0
        for local, (timestamp, frame) in enumerate(object_scene_frames("moving", length)):
            if local >= length*OBJECT_FPS or timestamp != local/OBJECT_FPS:
                raise ValueError("Unexpected synthetic clock")
            count += 1
            yield (offset*OBJECT_FPS + local)/OBJECT_FPS, frame
        if count != length*OBJECT_FPS:
            raise ValueError("Incomplete synthetic chunk")


def block_agreement(blocks):
    """Only equal-sized complete phase blocks are comparable."""
    full = [row["output_sha256"] for row in blocks if row["frames"] == BLOCK_FRAMES]
    return None if len(full) < 2 else len(set(full)) == 1


@dataclass(slots=True)
class _WaitLedger:
    """One serial stream. Partition lateness, without assigning a hardware cause."""

    previous_end: int | None = None
    carried_ns: int = 0
    additional_ns: int = 0
    service_late: int = 0
    carried_late: int = 0
    additional_late: int = 0
    over_two_periods: int = 0
    over_three_periods: int = 0
    streak: int = 0
    longest_streak: int = 0
    early_starts: int = 0

    def observe(self, due, begin, end):
        if end < begin or (self.previous_end is not None and begin < self.previous_end):
            raise ValueError("Nonmonotone serial clock")
        carried = 0 if self.previous_end is None else max(0, self.previous_end-due)
        wait = max(0, begin-due)
        service = end-begin
        response = wait+service
        self.previous_end = end
        self.carried_ns += carried
        self.additional_ns += wait-carried
        self.early_starts += begin < due
        self.over_two_periods += response > 2*PERIOD
        self.over_three_periods += response > 3*PERIOD
        if response <= PERIOD:
            self.streak = 0
            return
        self.streak += 1
        self.longest_streak = max(self.longest_streak, self.streak)
        if service > PERIOD:
            self.service_late += 1
        elif service+carried > PERIOD:
            self.carried_late += 1
        else:
            self.additional_late += 1

    def report(self, times, late):
        if (self.carried_ns+self.additional_ns != sum(times["queue_wait"])
                or self.service_late+self.carried_late+self.additional_late != late):
            raise ValueError("Inconsistent wait accounting")
        result = asdict(self)
        del result["previous_end"], result["streak"]
        ordered = sorted(times["response"])
        result["response_p99_ns"] = ordered[(99*len(ordered)-1)//100]
        result["response_p999_ns"] = ordered[(999*len(ordered)-1)//1000]
        return result


def replay(detector, seconds, *, paced=True, memory_probe=None, diagnose_wait=False):
    from sanvic.detection import DetectionSession
    from sanvic.engine import Engine, Settings
    from sanvic.episodes import EpisodeSegmenter, EpisodeSettings
    from sanvic.object_evaluation import Box, ObjectBox, ObjectEvaluator, ObjectPrediction, box_iou
    from sanvic.synthetic import object_scene_reference

    validate_seconds(seconds)
    if type(diagnose_wait) is not bool or (diagnose_wait and paced is not True):
        raise ValueError("Wait diagnostics require paced replay")
    ledger = _WaitLedger() if diagnose_wait else None
    engine = Engine(Settings(idle_fps=25, active_fps=25))
    session = DetectionSession(detector, max_frames=16, max_fps=25)
    episodes = EpisodeSegmenter(EpisodeSettings(motion_threshold=engine.cfg.motion_threshold,
                                quiet_seconds=engine.cfg.hold_seconds, max_gap_seconds=1))
    evaluation = ObjectEvaluator()
    frames = iter(moving_frames(seconds))
    previous = None
    links = fragments = completed = misses = 0
    keys = ("render", "engine", "prepare", "upload", "forward", "download",
            "decode", "tracking_eval", "service", "queue_wait", "response")
    times = {key: array('Q') for key in keys}
    blocks = []
    digest = sha256()
    cpu, start = process_time_ns(), clock()
    for i in range(seconds*25):
        due = start+i*PERIOD
        delay = due-clock()
        if paced and delay > 0:
            sleep(delay/1e9)
        begin = clock()
        t, frame = next(frames)
        rendered = clock()
        status = engine.process(frame, t)
        completed += episodes.update(t, status["motion"]) is not None
        processed = clock()
        detections = session.observe(frame, t) if status["sampled"] else None
        if detections is None:
            raise ValueError("Unexpected skipped frame")
        detected = clock()
        predicted = [ObjectPrediction(ObjectBox(d.class_id, Box(*(v/640 for v in d.box_xyxy))),
                                      d.score) for d in detections]
        evaluation.update(object_scene_reference("moving", i), predicted)
        boxes = [p.object.box for p in predicted if p.object.class_id == 11]
        current = boxes[0] if len(boxes) == 1 else None
        if current is None:
            misses += 1
        elif previous is not None and box_iou(previous, current) >= .5:
            links += 1
        else:
            fragments += 1
        previous = current
        digest.update(json.dumps([asdict(d) for d in detections], sort_keys=True,
                                 allow_nan=False).encode())
        digest.update(b"\n")
        end = clock()
        if ledger is not None:
            ledger.observe(due, begin, end)
        wait = max(0, begin-due) if paced else 0
        values = (rendered-begin, processed-rendered, *detector.last, end-detected,
                  end-begin, wait, wait+end-begin)
        for key, value in zip(keys, values, strict=True):
            times[key].append(value)
        if (i+1) % BLOCK_FRAMES == 0 or i+1 == seconds*25:
            first = (i//BLOCK_FRAMES)*BLOCK_FRAMES
            blocks.append(dict(first_frame=first, frames=i+1-first,
                               elapsed_ns=end-start, output_sha256=digest.hexdigest(),
                               memory=None if memory_probe is None else memory_probe()))
            digest = sha256()
    if next(frames, None) is not None:
        raise ValueError("Unexpected extra frame")
    wall_ns = clock()-start
    cpu_ns = process_time_ns()-cpu
    completed += episodes.finish() is not None
    summary = session.summary()
    summary.pop("observations")
    result = dict(engine=engine.stats(), session=summary, evaluation=evaluation.summary(),
                wall_ns=wall_ns, cpu_ns=cpu_ns, paced=paced, motion_episodes=completed,
                adjacent_links=links, track_fragments=fragments, missing_or_ambiguous=misses,
                late_frames=sum(x > PERIOD for x in times["response"]),
                stage_ns={k: describe(v) for k, v in times.items()},
                seconds=seconds, timing_payload_bytes=sum(len(v)*v.itemsize for v in times.values()),
                blocks=blocks, deterministic_full_blocks=block_agreement(blocks),
                service_blocks_ns=[describe(times["service"][i:i+BLOCK_FRAMES])
                                   for i in range(0, len(times["service"]), BLOCK_FRAMES)],
                response_blocks_ns=[describe(times["response"][i:i+BLOCK_FRAMES])
                                    for i in range(0, len(times["response"]), BLOCK_FRAMES)])

    if ledger is not None:
        result["wait_diagnostic"] = ledger.report(times, result["late_frames"])
    return result


def preflight(payload, device, settings):
    import cv2
    from sanvic.detection import prepare_input, decode_output
    from sanvic.synthetic import object_scene_frames
    from tools.detector_ort_probe import compare

    net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    rows = []
    preparer = SquareInput()
    for i, (_, frame) in enumerate(object_scene_frames("moving")):
        if i not in (2, 8, 17, 29, 43):
            continue
        blob, scales = prepare_input(frame)
        net.setInput(blob)
        ref = net.forward()
        prepared, prepared_scales = preparer.prepare(frame)
        same_prepared = prepared_scales == scales and np.array_equal(prepared, blob)
        raw, _ = device.forward(prepared)
        ordinary, = device.session.run(None, {device.session.get_inputs()[0].name: blob})
        args = (frame.shape[:2], scales, settings)
        row = compare(ref, raw, decode_output(ref, *args), decode_output(raw, *args),
                      settings.score_threshold)
        rows.append(dict(index=i, input_sha256=sha256(frame).hexdigest(),
                         same_prepared_blob=same_prepared,
                         same_cuda_tensor=np.array_equal(raw, ordinary), **row))
    return rows


def main():
    import cv2
    import onnxruntime as ort
    from sanvic import detection as d
    from tools.detector_ort_bench import loaded_modules
    from tools.physical_host_preflight import checkout_revision, process_memory
    from tools.detector_soak_memory import sample_soak_memory

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--diagnose-wait", action="store_true")
    args = parser.parse_args()
    validate_seconds(args.seconds)
    revision = dict(sha=args.sha, tracked_changes=False, untracked_files=False)
    if (checkout_revision() != revision or args.report.exists() or ort.__version__ != "1.22.0"
            or CUDA not in ort.get_available_providers() or np.__version__ != "2.5.5"
            or cv2.__version__ != "4.14.0"):
        raise ValueError("Check pinned checkout, packages, CUDA and fresh report path")
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    ort.preload_dlls()
    payload = d._verified_model_bytes(args.model, d.MODEL_SIZE_BYTES, d.MODEL_SHA256)
    opts = ort.SessionOptions()
    opts.enable_profiling = False
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    opts.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
    session = ort.InferenceSession(payload, sess_options=opts,
                                   providers=[(CUDA, {"device_id": "0", "use_tf32": "0"})])
    session.disable_fallback()
    if (session.get_providers()[:1] != [CUDA]
            or session.get_provider_options()[CUDA].get("use_tf32") != "0"):
        raise ValueError("Expected CUDA without TF32")
    device = Device(ort, session)
    settings = d.DetectionSettings()
    rows = preflight(payload, device, settings)
    del payload
    result = dict(revision=revision, model_sha256=d.MODEL_SHA256, ort=ort.__version__,
                  providers=session.get_providers(), profiling=False, parity=rows,
                  modules=loaded_modules(), physical_validated=False)
    ok = len(rows) == 5 and all(r["same_prepared_blob"] and r["same_cuda_tensor"] and r["same_class_order"]
                                and not r["threshold_flips"] for r in rows)
    if ok:
        def sample_memory():
            return sample_soak_memory(process_memory)

        result["memory_before"] = sample_memory()
        with monitor(result):
            result["flow"] = replay(Adapter(device, settings), args.seconds,
                                    memory_probe=sample_memory, diagnose_wait=args.diagnose_wait)
        result["memory_after"] = sample_memory()
    if checkout_revision() != revision:
        raise ValueError("Checkout changed")
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
    if not ok:
        raise SystemExit("Parity discrepancy. Review partial report.")
    if result["flow"]["deterministic_full_blocks"] is False:
        raise SystemExit("Output divergence. Review report.")


if __name__ == "__main__":
    main()
