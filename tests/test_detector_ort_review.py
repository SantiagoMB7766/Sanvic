from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools.detector_ort_bench import on_search_path
from tools.detector_ort_review import review


class ReviewTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.model = "e"*64
        revision = dict(sha="a"*40, tracked_changes=False, untracked_files=False)
        self.write("environment", dict(revision=revision, model_sha256=self.model,
                   packages={"onnxruntime-gpu": "1.22.0", "numpy": "2.5.5",
                             "opencv-python": "4.14.0.94"}))
        self.inputs = [k*64 for k in "123"]
        self.status = {}
        for backend in ("cpu", "cuda"):
            provider = backend.upper()+"ExecutionProvider"
            frames = [dict(input_sha256=h, counts=[0, 0], ort_detections=[],
                           threshold_flips=0, same_class_order=True, raw_max_abs=0,
                           positional_box_max_abs=[], positional_score_deltas=[],
                           exact_detections=True) for h in self.inputs]
            timing = {}
            for key in ("opencv", "ort"):
                transfer = 1 if backend == "cuda" and key == "ort" else None
                rows = [dict(cycle=i//3, index=i%3, warmup=i < 3, detections=0,
                             output_sha256=self.inputs[i%3], matches_probe=True,
                             preprocess_ns=1, backend_ns=4, postprocess_ns=2,
                             forward_ns=2, upload_bind_ns=transfer, download_ns=transfer,
                             total_ns=7, cpu_ns=0) for i in range(12)]
                timing[key] = dict(rows=rows, stable=True, memory_before=dict(status="unavailable"),
                                   memory_after=dict(status="unavailable"))
            self.report = dict(revision=revision, model_sha256=self.model, ort="1.22.0",
                               numpy="2.5.5", opencv="4.14.0", requested=provider,
                               profiling_enabled=True, timing=timing, frames=frames,
                               placement=dict(kernel_events={provider: 2}, other_providers=[]))
            self.status[backend] = dict(inputs=self.inputs, exit_code=0,
                                        sha256=self.write(backend, self.report))
        self.write("status", self.status)

    def write(self, name, data):
        raw = json.dumps(data).encode()
        (self.folder / (name+".json")).write_bytes(raw)
        return sha256(raw).hexdigest()

    def reject(self):
        self.status["cuda"]["sha256"] = self.write("cuda", self.report)
        self.write("status", self.status)
        with self.assertRaises(ValueError):
            review(self.folder, self.model)

    def test_valid_and_digest(self):
        result = review(self.folder, self.model)
        self.assertEqual(result["cuda"]["ort"]["n"], 9)
        self.assertTrue(result["cuda"]["ort"]["cpu_all_zero"])
        self.assertIsNone(result["cpu_cuda"][0]["max_box_delta"])
        self.write("cpu", {})
        with self.assertRaises(ValueError):
            review(self.folder, self.model)

    def test_reject_drift_clock_and_warmup(self):
        row = self.report["timing"]["ort"]["rows"][4]
        for key, value in (("output_sha256", "9"*64), ("index", 2), ("warmup", True),
                           ("cpu_ns", False), ("forward_ns", 3), ("total_ns", 6)):
            old, row[key] = row[key], value
            self.reject()
            row[key] = old

    def test_reject_mixed_placement(self):
        self.report["placement"]["kernel_events"]["CPUExecutionProvider"] = 1
        self.reject()

    def test_reject_inconsistent_inputs(self):
        self.report["frames"][0]["input_sha256"] = "9"*64
        self.reject()

    def test_dll_search_does_not_require_executable_bit(self):
        (self.folder / "example.dll").touch()
        self.assertTrue(on_search_path("example.dll", str(self.folder)))
        self.assertFalse(on_search_path("example.dll", ""))
