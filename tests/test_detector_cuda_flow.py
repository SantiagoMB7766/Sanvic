from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from tools.detector_cuda_flow import (
    BLOCK_FRAMES, Device, SquareInput, block_agreement, describe, moving_frames, replay, telemetry,
)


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
        self.assertEqual(result["timing_payload_bytes"], 25*11*8)
        self.assertEqual(result["blocks"][0]["frames"], 25)
        self.assertIsNone(result["deterministic_full_blocks"])
        self.assertEqual(result["response_blocks_ns"][0]["n"], 25)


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


class LongFlowTests(TestCase):
    def test_chunk_phase_and_continuous_clock(self):
        from unittest.mock import patch

        calls = []

        def fixture(scene, seconds):
            self.assertEqual(scene, "moving")
            calls.append(seconds)
            for i in range(seconds*25):
                yield i/25, i % 50

        with patch("sanvic.synthetic.object_scene_frames", fixture):
            frames = list(moving_frames(121))
        self.assertEqual(calls, [120, 1])
        self.assertEqual(len(frames), 3025)
        self.assertTrue(all(t == i/25 and phase == i % 50
                            for i, (t, phase) in enumerate(frames)))
        self.assertEqual(frames[3000], (120, 0))

    def test_invalid_budget_and_incomplete_source(self):
        from unittest.mock import patch

        for seconds in (True, 0, -1, 1801, 1.0):
            with self.assertRaises(ValueError):
                next(moving_frames(seconds))
        with patch("sanvic.synthetic.object_scene_frames", return_value=iter([(0, None)])):
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                list(moving_frames(1))

    def test_block_agreement_ignores_partial(self):
        a = dict(frames=BLOCK_FRAMES, output_sha256="a")
        b = dict(frames=BLOCK_FRAMES, output_sha256="b")
        partial = dict(frames=25, output_sha256="b")
        self.assertIsNone(block_agreement([a, partial]))
        self.assertTrue(block_agreement([a, a, partial]))
        self.assertFalse(block_agreement([a, b, partial]))

    def test_probe_at_final_partial_block(self):
        from sanvic.detection import Detection
        from sanvic.synthetic import object_scene_reference

        class Fake:
            last = (0, 0, 0, 0, 0)
            index = 0

            def metadata(self):
                return {}

            def detect(self, frame):
                box = object_scene_reference("moving", self.index)[0].box
                self.index += 1
                return (Detection(11, "stop", .9,
                                  tuple(640*x for x in (box.x1, box.y1, box.x2, box.y2))),)

        detector = Fake()
        samples = []

        def probe():
            samples.append(detector.index)
            return {"status": "available"}

        result = replay(detector, 1, paced=False, memory_probe=probe)
        self.assertEqual(samples, [25])
        self.assertEqual(result["blocks"][0]["memory"], {"status": "available"})
        self.assertEqual(result["blocks"][0]["first_frame"], 0)
        self.assertEqual(len(result["blocks"][0]["output_sha256"]), 64)
