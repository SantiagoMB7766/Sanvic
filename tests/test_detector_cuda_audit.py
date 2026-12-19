from copy import deepcopy
from unittest import TestCase

from tools.detector_cuda_audit import audit, late_bounds, unique_object


def fixture():
    n = 3000
    row = dict(n=250, mean=20_000_000, median=20_000_000,
               p95=30_000_000, maximum=50_000_000)
    blocks = [dict(first_frame=i*250, frames=250, elapsed_ns=(i+1)*10**10,
                   output_sha256="a"*64, memory=dict(status="available",
                   current_resident_bytes=(100+i)*2**20)) for i in range(12)]
    return dict(flow=dict(seconds=120, engine=dict(input_frames=n, sampled_frames=n),
                          session=dict(frames_inferred=n, retained_frames=16,
                                       evicted_frames=n-16),
                          evaluation=dict(frames_evaluated=n),
                          timing_payload_bytes=n*88, blocks=blocks,
                          service_blocks_ns=[dict(row) for _ in blocks],
                          response_blocks_ns=[dict(row) for _ in blocks],
                          wall_ns=120*10**9, cpu_ns=60*10**9, paced=True,
                          deterministic_full_blocks=True, late_frames=50,
                          stage_ns=dict(service=dict(row, n=n), response=dict(row, n=n))))


class AuditTests(TestCase):
    def test_summary_and_bounds(self):
        result = audit(fixture())
        self.assertEqual(result["observed_fps"], 25)
        self.assertEqual(result["first_last_six_resident_mib"], [102.5, 108.5])
        self.assertEqual(result["first_last_six_response_p95_ms"], [30, 30])
        self.assertEqual(result["late_bounds_from_blocks"], [12, 144])
        self.assertEqual(result["late_frames"], 50)

    def test_nearest_rank_bounds(self):
        row = dict(n=250, p95=40_000_000, maximum=40_000_000)
        self.assertEqual(late_bounds(row), (0, 0))
        self.assertEqual(late_bounds(dict(row, maximum=40_000_001)), (1, 12))
        self.assertEqual(late_bounds(dict(row, p95=40_000_001, maximum=40_000_001)),
                         (13, 250))

    def test_inconsistent_reports(self):
        for key, value in (("late_frames", 11), ("late_frames", 145),
                           ("timing_payload_bytes", 1),
                           ("deterministic_full_blocks", False)):
            data = fixture()
            data["flow"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                audit(data)
        for key, value in (("first_frame", 1), ("elapsed_ns", 0), ("output_sha256", "bad")):
            data = fixture()
            data["flow"]["blocks"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(data)
        data = fixture()
        data["flow"]["response_blocks_ns"][0]["mean"] += 2000
        with self.assertRaises(ValueError):
            audit(data)

    def test_missing_memory_and_divergence_are_distinct(self):
        data = fixture()
        data["flow"]["blocks"][0]["memory"] = None
        data["flow"]["blocks"][1]["output_sha256"] = "b"*64
        data["flow"]["deterministic_full_blocks"] = False
        result = audit(deepcopy(data))
        self.assertFalse(result["deterministic_full_blocks"])
        self.assertIsNone(result["first_last_six_resident_mib"])

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            unique_object([("x", 1), ("x", 2)])
