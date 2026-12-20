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


def timed_fixture(seconds):
    from tools.detector_cuda_flow import PERIOD, _WaitLedger, describe

    flow = fixture()["flow"]
    n = 25*seconds
    flow["seconds"] = seconds
    flow["wall_ns"] = (n+10)*PERIOD
    flow["timing_payload_bytes"] = 88*n
    flow["engine"].update(input_frames=n, sampled_frames=n)
    flow["session"].update(frames_inferred=n, evicted_frames=n-16)
    flow["evaluation"]["frames_evaluated"] = n
    flow["blocks"] = flow["blocks"][:(n+249)//250]
    for b in flow["blocks"]:
        b["frames"] = min(250, n-b["first_frame"])
        b["elapsed_ns"] = (b["first_frame"]+b["frames"])*PERIOD
    flow["deterministic_full_blocks"] = True if n >= 500 else None
    clock = _WaitLedger()
    end = 0
    times = dict(service=[], queue_wait=[], response=[])
    for i in range(n):
        due = i*PERIOD
        begin = max(end, due) + (PERIOD if i % 97 == 13 else 0)
        service = 3*PERIOD+1 if i % 83 == 7 else PERIOD//2
        end = begin+service
        clock.observe(due, begin, end)
        times["queue_wait"].append(begin-due)
        times["service"].append(service)
        times["response"].append(end-due)
    flow["stage_ns"] = {k: describe(v) for k, v in times.items()}
    for key in ("service", "response"):
        flow[key+"_blocks_ns"] = [describe(times[key][i:i+250]) for i in range(0, n, 250)]
    flow["late_frames"] = sum(x > PERIOD for x in times["response"])
    flow["wait_diagnostic"] = clock.report(times, flow["late_frames"])
    return dict(flow=flow)


class WaitAuditTests(TestCase):
    def test_paced_reports_and_legacy_shape(self):
        for seconds in (1, 10, 11, 20, 21, 120):
            report = timed_fixture(seconds)
            result = audit(report)
            del report["flow"]["wait_diagnostic"]
            self.assertEqual(audit(report), result)

    def test_incompatible_wait_summaries(self):
        report = timed_fixture(21)
        for key, value in (("carried_ns", 0), ("additional_ns", 0),
                           ("longest_streak", 0), ("longest_streak", 525),
                           ("service_late", 0), ("carried_late", True),
                           ("early_starts", -1), ("response_p99_ns", 0),
                           ("over_two_periods", 0), ("over_three_periods", 0)):
            data = deepcopy(report)
            data["flow"]["wait_diagnostic"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                audit(data)
        report["flow"]["paced"] = False
        with self.assertRaises(ValueError):
            audit(report)

    def test_threshold_equality_and_isolated_rank_collision(self):
        from tools.detector_cuda_audit import _above_bounds

        row = dict(n=250, maximum=120_000_000, p95=80_000_000)
        self.assertEqual(_above_bounds(row, 80_000_000), (1, 12))
        self.assertEqual(_above_bounds(row, 120_000_000), (0, 0))

    def test_short_report_tail_must_equal_maximum(self):
        report = timed_fixture(1)
        report["flow"]["wait_diagnostic"]["response_p99_ns"] -= 1
        with self.assertRaises(ValueError):
            audit(report)
