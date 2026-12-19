from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from tools.detector_cuda_flow import Device, SquareInput, describe, replay, telemetry


class FlowTests(TestCase):
    def test_one_pair_of_allocations_and_sync(self):
        calls = []
        def event(name, value=None):
            def action(*args):
                calls.append(name)
                return value
            return action

        value = SimpleNamespace(update_inplace=event("upload"))
        ort = SimpleNamespace(OrtValue=SimpleNamespace(
            ortvalue_from_shape_and_type=event("alloc", value)))
        binding = SimpleNamespace(bind_ortvalue_input=event("in"), bind_ortvalue_output=event("out"),
                                  synchronize_inputs=event("sync_in"),
                                  synchronize_outputs=event("sync_out"),
                                  copy_outputs_to_cpu=event("copy", ["raw"]))
        info = lambda: [SimpleNamespace(name="tensor")]
        session = SimpleNamespace(io_binding=lambda: binding, get_inputs=info, get_outputs=info,
                                  run_with_iobinding=event("run"))
        device = Device(ort, session)
        x = np.empty((1, 3, 640, 640), np.float32)
        with self.assertRaises(ValueError):
            device.forward(x[:, :, :, ::-1])
        for _ in range(2):
            self.assertEqual(device.forward(x)[0], "raw")
        self.assertEqual(calls, ["alloc", "alloc", "in", "out"] +
                         ["upload", "sync_in", "run", "sync_out", "copy"]*2)

    def test_counter_unavailable(self):
        data = telemetry(["12, N/A, 0, 41", "bad", "14, NaN, 1, 42"])
        self.assertEqual(data["samples"], [[12, None, 0, 41], [14, None, 1, 42]])
        self.assertEqual(describe(range(1, 21))["p95"], 19)

    def test_real_engine_with_one_missing_detection(self):
        from sanvic.detection import Detection
        from sanvic.synthetic import object_scene_reference

        class Fake:
            last = (0, 0, 0, 0, 0)
            index = 0

            def metadata(self):
                return {}

            def detect(self, frame):
                i = self.index
                self.index += 1
                box = object_scene_reference("moving", i)[0].box
                xyxy = tuple(640*x for x in (box.x1, box.y1, box.x2, box.y2))
                return () if i == 10 else (Detection(11, "stop", .9, xyxy),)

        result = replay(Fake(), 1, paced=False)
        self.assertEqual(result["engine"]["sampled_frames"], 25)
        self.assertEqual(result["evaluation"]["frames_evaluated"], 25)
        self.assertEqual(result["session"]["evicted_frames"], 9)
        self.assertEqual(result["missing_or_ambiguous"], 1)
        self.assertEqual(result["track_fragments"], 2)
        self.assertEqual(result["adjacent_links"], 22)


class SquareInputTests(TestCase):
    def test_exact_rgb_float_and_reuse(self):
        from sanvic.detection import prepare_input

        rng = np.random.default_rng(42)
        preparer = SquareInput()
        for shape in ((640, 640, 3), (480, 640, 3), (640, 640, 3)):
            frame = rng.integers(0, 256, shape, dtype=np.uint8)
            for view in (frame, frame[:, ::-1]):
                expected, scales = prepare_input(view)
                before = view.copy()
                got, got_scales = preparer.prepare(view)
                np.testing.assert_array_equal(got, expected)
                np.testing.assert_array_equal(view, before)
                self.assertEqual(got_scales, scales)
                self.assertEqual(got.dtype, np.float32)
                self.assertTrue(got.flags.c_contiguous)
                if shape[:2] == (640, 640):
                    self.assertIs(got, preparer.blob)

    def test_invalid_frame(self):
        with self.assertRaises(ValueError):
            SquareInput().prepare(np.zeros((640, 640, 3), dtype=np.float32))
