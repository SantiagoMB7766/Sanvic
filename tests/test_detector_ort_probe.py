from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from tools.detector_ort_probe import compare, placement


class ProbeTests(TestCase):
    def test_placement(self):
        def event(provider):
            return dict(cat="Node", name="op_kernel_time", args=dict(provider=provider))

        for events in ([], [event("cpu")], [event("gpu"), event(None)]):
            with self.assertRaises(ValueError):
                placement(events, "gpu")
        result = placement([event("gpu"), event("cpu"), event("gpu")], "gpu")
        self.assertEqual(result["other_providers"], ["cpu"])
        self.assertEqual(result["kernel_events"], dict(gpu=2, cpu=1))

    def test_threshold_empty_and_order(self):
        a = np.zeros((1, 8400, 85), dtype=np.float32)
        b = a.copy()
        b[0, 1, 4:6] = [1, .4]
        x = SimpleNamespace(class_id=0, box_xyxy=(1, 2, 3, 4), score=.5)
        y = SimpleNamespace(class_id=1, box_xyxy=(1, 2, 4, 4), score=.75)
        self.assertTrue(compare(a, a, (), (), .4)["exact_detections"])
        row = compare(a, b, (), (x,), .4)
        self.assertEqual(row["threshold_flips"], 1)
        self.assertEqual(row["counts"], [0, 1])
        row = compare(a, b, (x, y), (y, x), .4)
        self.assertFalse(row["same_class_order"])
        self.assertEqual(row["positional_score_deltas"], [.25, .25])
        self.assertEqual(row["positional_box_max_abs"], [1, 1])

    def test_invalid_output(self):
        a = np.zeros((1, 8400, 85), dtype=np.float32)
        for bad in (a[0], a.astype(float), a + np.nan):
            with self.assertRaises(ValueError):
                compare(a, bad, (), (), .4)
