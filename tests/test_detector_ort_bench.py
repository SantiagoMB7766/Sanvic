from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from tools.detector_ort_bench import bound_forward, host_forward, measure


class BenchTests(TestCase):
    def test_device_order_and_brackets(self):
        calls = []
        def event(name, result=None):
            def call(*args):
                calls.append((name, args))
                return result
            return call

        binding = SimpleNamespace(
            bind_ortvalue_input=event("input"), bind_output=event("output"),
            synchronize_inputs=event("sync_in"), synchronize_outputs=event("sync_out"),
            copy_outputs_to_cpu=event("copy", ["raw"]))
        session = SimpleNamespace(io_binding=lambda: binding, run_with_iobinding=event("run"))
        ort = SimpleNamespace(OrtValue=SimpleNamespace(ortvalue_from_numpy=event("upload", "gpu")))
        with patch("tools.detector_ort_bench.perf_counter_ns", side_effect=[0, 3, 8, 12]):
            raw, costs = bound_forward(session, ort, "blob", "in", "out")
        self.assertEqual(raw, "raw")
        self.assertEqual(costs, dict(upload_bind_ns=3, forward_ns=5, download_ns=4))
        self.assertEqual([x[0] for x in calls],
                         ["upload", "input", "output", "sync_in", "run", "sync_out", "copy"])
        self.assertEqual(calls[2][1], ("out", "cuda", 0))

    def test_warmup_and_drift(self):
        frame = np.ones((2, 2, 3))
        raw = np.zeros((1, 8400, 85), dtype=np.float32)
        def run(expected):
            return measure([frame]*3, lambda f: (f, None),
                           lambda b: host_forward(lambda blob: raw, b),
                           lambda *args: (), lambda a: a.size, [expected]*3, lambda: {})
        result = run((12, 12, raw.size))
        self.assertTrue(result["stable"])
        self.assertEqual(sum(not x["warmup"] for x in result["rows"]), 9)
        for row in result["rows"]:
            self.assertIsNone(row["download_ns"])
            self.assertEqual(row["total_ns"], sum(row[k] for k in
                             ("preprocess_ns", "backend_ns", "postprocess_ns")))
        self.assertFalse(run((12, 12, 0))["stable"])
        with self.assertRaises(ValueError):
            run((12, 13, raw.size))
