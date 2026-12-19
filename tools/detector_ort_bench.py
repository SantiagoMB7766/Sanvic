"""Small synthetic diagnostic. Host timings include API overhead and profiling."""

from time import perf_counter_ns, process_time_ns

import numpy as np


DLLS = ("cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll",
            "cufft64_11.dll", "cudnn64_9.dll", "vcruntime140.dll", "msvcp140.dll")


def on_search_path(name, search_path):
    import os
    from pathlib import Path
    # DLLs are not commands. Do not filter by PATHEXT or add the current directory.
    return any((Path(entry.strip('"')) / name).is_file()
               for entry in search_path.split(os.pathsep) if entry.strip('"'))


def loaded_modules():
    """Snapshot by basename only. No path disclosure, DLL load or handle release."""
    import sys
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    handle = ctypes.WinDLL("kernel32").GetModuleHandleW
    handle.argtypes = [wintypes.LPCWSTR]
    handle.restype = wintypes.HMODULE
    return {name: bool(handle(name)) for name in DLLS}


def bound_forward(session, ort, blob, input_name, output_name):
    """Synchronous host brackets, not pure GPU kernel or PCIe timings."""
    start = perf_counter_ns()
    binding = session.io_binding()
    value = ort.OrtValue.ortvalue_from_numpy(blob, "cuda", 0)
    binding.bind_ortvalue_input(input_name, value)
    binding.bind_output(output_name, "cuda", 0)
    binding.synchronize_inputs()
    uploaded = perf_counter_ns()
    session.run_with_iobinding(binding)
    binding.synchronize_outputs()
    computed = perf_counter_ns()
    result, = binding.copy_outputs_to_cpu()
    downloaded = perf_counter_ns()
    return result, dict(upload_bind_ns=uploaded-start, forward_ns=computed-uploaded,
                        download_ns=downloaded-computed)


def host_forward(run, blob):
    start = perf_counter_ns()
    result = run(blob)
    return result, dict(upload_bind_ns=None, forward_ns=perf_counter_ns()-start,
                        download_ns=None)


def measure(frames, prepare, forward, decode, digest, expected, memory):
    """One warmup cycle and three measured cycles. Keep individual observations."""
    if len(frames) != 3 or len(expected) != 3:
        raise ValueError("Expected three reference frames")
    rows = []
    before = memory()
    for cycle in range(4):
        for index, frame in enumerate(frames):
            cpu = process_time_ns()
            start = perf_counter_ns()
            blob, scales = prepare(frame)
            prepared = perf_counter_ns()
            output, stages = forward(blob)
            returned = perf_counter_ns()
            detections = decode(output, frame.shape[:2], scales)
            end = perf_counter_ns()
            elapsed_cpu = process_time_ns()-cpu
            if output.dtype != np.float32 or output.shape != (1, 8400, 85):
                raise ValueError("Unexpected output tensor")
            # Hashing and RSS sampling are intentionally outside timed brackets.
            image_hash, tensor_hash, result_hash = expected[index]
            if digest(frame) != image_hash or digest(blob) != tensor_hash:
                raise ValueError("Input changed")
            actual = digest(output)
            rows.append(dict(cycle=cycle, warmup=cycle == 0, index=index,
                             preprocess_ns=prepared-start, backend_ns=returned-prepared,
                             postprocess_ns=end-returned, total_ns=end-start, cpu_ns=elapsed_cpu,
                             detections=len(detections), output_sha256=actual,
                             matches_probe=actual == result_hash, **stages))
    return dict(rows=rows, memory_before=before, memory_after=memory(),
                stable=all(r["matches_probe"] for r in rows))


def benchmark(session, ort, net, frames, cuda, expected, settings):
    from sanvic import detection as d
    from tools.detector_soak import _digest
    from tools.detector_soak_memory import sample_soak_memory
    from tools.physical_host_preflight import process_memory

    input_info, = session.get_inputs()
    output_info, = session.get_outputs()

    def opencv(blob):
        net.setInput(blob)
        return net.forward()

    def runtime(blob):
        out, = session.run(None, {input_info.name: blob})
        return out

    def execute(blob):
        if cuda:
            return bound_forward(session, ort, blob, input_info.name, output_info.name)
        return host_forward(runtime, blob)

    def decode(output, size, scales):
        return d.decode_output(output, size, scales, settings)

    def memory():
        return sample_soak_memory(process_memory)

    return {key: measure(frames, d.prepare_input, forward, decode, _digest,
                         [(image, blob, pair[key]) for image, blob, pair in expected], memory)
            for key, forward in (("opencv", lambda blob: host_forward(opencv, blob)),
                                 ("ort", execute))}


def run_aorus():
    """Run from a clean disposable checkout, with a preselected local Python."""
    import argparse
    from hashlib import sha256
    from importlib.metadata import PackageNotFoundError, version
    import json
    import os
    from pathlib import Path
    import platform
    import shutil
    import subprocess
    import sys
    import tempfile

    from sanvic import detection as d
    from tools.physical_host_preflight import checkout_revision

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("model", type=Path)
    parser.add_argument("sha")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    revision = dict(sha=args.sha, tracked_changes=False, untracked_files=False)
    if (sys.platform != "win32" or platform.machine() != "AMD64"
            or sys.version_info[:2] != (3, 12) or checkout_revision() != revision):
        raise ValueError("Expected clean pinned Windows AMD64 checkout and Python 3.12")
    d._verified_model_bytes(args.model, d.MODEL_SIZE_BYTES, d.MODEL_SHA256)
    folder = Path(tempfile.mkdtemp(prefix="ort-", dir=args.destination))
    print("Private results:", folder, flush=True)

    def save(name, value):
        with (folder / name).open("x", encoding="utf-8") as file:
            json.dump(value, file, indent=2, allow_nan=False)

    packages = {}
    for package in ("onnxruntime", "onnxruntime-gpu", "onnxruntime-directml",
                    "numpy", "opencv-python", "protobuf", "flatbuffers", "sympy",
                    "packaging", "coloredlogs", "humanfriendly", "mpmath", "pyreadline3",
                    "nvidia-cudnn-cu12", "nvidia-cuda-runtime-cu12", "torch"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            pass
    smi = shutil.which("nvidia-smi.exe")
    gpu = None
    if smi:
        proc = subprocess.run([smi, "--query-gpu=name,driver_version,memory.total",
                               "--format=csv,noheader"], capture_output=True, timeout=15)
        if proc.returncode == 0:
            gpu = proc.stdout.decode(errors="replace").strip()
    save("environment.json", dict(revision=revision, python=platform.python_version(),
                                   packages=packages, gpu=gpu, model_sha256=d.MODEL_SHA256,
                                   dll_on_path={k: on_search_path(k, os.environ.get("PATH", ""))
                                                for k in DLLS}))
    if (packages.get("onnxruntime-gpu") != "1.22.0" or "onnxruntime" in packages
            or "onnxruntime-directml" in packages or packages.get("numpy") != "2.5.5"
            or packages.get("opencv-python") != "4.14.0.94"):
        raise SystemExit("Environment inventory only. Check pinned packages.")
    results = {}
    for backend in ("cpu", "cuda"):
        report = folder / (backend + ".json")
        command = [sys.executable, "-m", "tools.detector_ort_probe", str(args.model),
                   "--timed", "--report", str(report)]
        if backend == "cuda":
            command.append("--cuda")
        try:
            run = subprocess.run(command, timeout=180, env={
                **os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                "PYTHONNOUSERSITE": "1"})
            code = run.returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
        if checkout_revision() != revision:
            raise RuntimeError("Checkout changed")
        record = dict(exit_code=code, sha256=None)
        if report.exists():
            raw = report.read_bytes()
            data = json.loads(raw)
            if data["revision"] != revision or data["model_sha256"] != d.MODEL_SHA256:
                raise ValueError("Report identity changed")
            record.update(sha256=sha256(raw).hexdigest(),
                          inputs=[row["input_sha256"] for row in data["frames"]])
        results[backend] = record
        if code != 0 and backend == "cpu":
            break
    save("status.json", results)
    if (len(results) != 2 or any(r["exit_code"] != 0 or not r["sha256"]
                                for r in results.values())
            or results["cpu"]["inputs"] != results["cuda"]["inputs"]):
        raise SystemExit("Incomplete or mixed execution. Preserve partial reports.")
    from tools.detector_ort_review import review
    save("audit.json", review(folder, d.MODEL_SHA256))


if __name__ == "__main__":
    run_aorus()
