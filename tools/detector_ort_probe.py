"""Optional, isolated YOLOX placement and parity probe. No downloads."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def placement(events, expected):
    counts = Counter()
    missing = 0
    for event in events:
        if event.get("cat") == "Node" and event.get("name", "").endswith("_kernel_time"):
            provider = event.get("args", {}).get("provider")
            if provider:
                counts[provider] += 1
            else:
                missing += 1
    if missing or not counts[expected]:
        raise ValueError("Missing or unattributed execution profile")
    return dict(kernel_events=dict(counts), other_providers=sorted(set(counts) - {expected}))


def compare(reference, candidate, left, right, threshold):
    """Report differences in original order, without matching or tolerance selection."""
    for raw in (reference, candidate):
        if (raw.shape != (1, 8400, 85) or raw.dtype != np.float32
                or not np.isfinite(raw).all()):
            raise ValueError("Expected finite FP32 YOLOX tensor")
    def mask(raw):
        return raw[0, :, 4] * raw[0, :, 5:].max(axis=1) >= threshold

    pairs = list(zip(left, right))
    return dict(
        raw_max_abs=float(np.max(np.abs(reference.astype(np.float64) - candidate))),
        threshold_flips=int(np.count_nonzero(mask(reference) != mask(candidate))),
        counts=[len(left), len(right)],
        same_class_order=[x.class_id for x in left] == [x.class_id for x in right],
        exact_detections=left == right,
        positional_score_deltas=[abs(float(x.score) - float(y.score)) for x, y in pairs],
        positional_box_max_abs=[max(abs(float(a) - float(b)) for a, b in
                                    zip(x.box_xyxy, y.box_xyxy, strict=True)) for x, y in pairs],
    )


def probe(path, cuda, *, timed=False):
    import cv2
    import onnxruntime as ort

    from sanvic import detection as d
    from sanvic.synthetic import stop_sign_frame
    from tools.detector_soak import _digest

    expected = "CUDAExecutionProvider" if cuda else "CPUExecutionProvider"
    if expected not in ort.get_available_providers():
        raise ValueError("Requested provider is unavailable")
    if cuda and timed and hasattr(ort, "preload_dlls"):
        ort.preload_dlls()
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    payload = d._verified_model_bytes(path, d.MODEL_SIZE_BYTES, d.MODEL_SHA256)
    net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    settings = d.DetectionSettings()
    sign = stop_sign_frame()
    frames = (np.zeros_like(sign), sign, np.roll(sign, 64, axis=1))
    rows = []
    expected_hashes = []
    timing = None
    with TemporaryDirectory() as folder:
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.enable_profiling = True
        options.profile_file_prefix = str(Path(folder) / "probe")
        providers = [(expected, {"use_tf32": "0"})] if cuda else [expected]
        session = ort.InferenceSession(payload, sess_options=options, providers=providers)
        try:
            session.disable_fallback()
            if session.get_providers()[:1] != [expected]:
                raise ValueError("Unexpected session provider")
            if cuda and session.get_provider_options()[expected].get("use_tf32") != "0":
                raise ValueError("Cannot verify TF32 is disabled")
            input_info, = session.get_inputs()
            for frame in frames:
                digest = _digest(frame)
                blob, scales = d.prepare_input(frame)
                before = _digest(blob)
                net.setInput(blob)
                ref = net.forward()
                if _digest(blob) != before:
                    raise ValueError("OpenCV changed the input")
                out, = session.run(None, {input_info.name: blob})
                if _digest(blob) != before or _digest(frame) != digest:
                    raise ValueError("Input changed")
                args = (frame.shape[:2], scales, settings)
                left = d.decode_output(ref, *args)
                right = d.decode_output(out, *args)
                rows.append(dict(input_sha256=digest, **compare(
                    ref, out, left, right, settings.score_threshold)))
                if timed:
                    rows[-1]["ort_detections"] = [dict(class_id=x.class_id, score=x.score,
                                                       box_xyxy=x.box_xyxy) for x in right]
                expected_hashes.append((digest, before, dict(opencv=_digest(ref), ort=_digest(out))))
            if timed:
                from tools.detector_ort_bench import benchmark
                timing = benchmark(session, ort, net, frames, cuda, expected_hashes, settings)
        finally:
            profile = session.end_profiling()
        if not profile:
            raise ValueError("Missing profile")
        placed = placement(json.loads(Path(profile).read_text(encoding="utf-8")), expected)
    result = dict(model_sha256=d.MODEL_SHA256, ort=ort.__version__, opencv=cv2.__version__,
                numpy=np.__version__, requested=expected, placement=placed, frames=rows,
                equivalence_validated=False)
    if timed:
        from tools.detector_ort_bench import loaded_modules
        result.update(timing=timing, profiling_enabled=True, vram_bytes=None,
                      loaded_modules=loaded_modules())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", type=Path)
    parser.add_argument("--cuda", action="store_true")
    parser.add_argument("--timed", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = probe(args.model, args.cuda, timed=args.timed)
    if args.report:
        from tools.physical_host_preflight import checkout_revision
        result["revision"] = checkout_revision()
        with args.report.open("x", encoding="utf-8") as file:
            json.dump(result, file, indent=2, allow_nan=False)
            file.write("\n")
    else:
        print(json.dumps(result, indent=2, allow_nan=False))
    if result["placement"]["other_providers"]:
        raise SystemExit(2)
    if args.timed and not all(row["stable"] for row in result["timing"].values()):
        raise SystemExit(3)


if __name__ == "__main__":
    main()
