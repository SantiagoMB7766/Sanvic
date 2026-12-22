from hashlib import sha256

import cv2
import pytest

from sanvic import coreml_detector as ml, detection
from sanvic.detector_lifecycle import Authority, Candidate
from test_visual_crossing_execute import Frame, fixture, opener
from test_visual_crossing_lab import bottle
from tools import archive_cost
from tools.archive_cost import FrameClock, instrument, summarize
from tools.archive_deadlines import deadline_report, pressure_report
from tools.visual_delivery import frame_plan_digest, run_local_archive


def test_split_wait_respects_deadlines_after_early_late_and_interrupted_sleep(monkeypatch):
    now = 0
    waits = []

    def sleep(seconds):
        nonlocal now
        waits.append(round(seconds * 10**9))
        if len(waits) == 1:
            raise InterruptedError
        if len(waits) > 5:
            now += waits[-1]

    monkeypatch.setattr(archive_cost, "perf_counter_ns", lambda: now)
    monkeypatch.setattr(archive_cost, "sleep", sleep)
    with pytest.raises(ValueError):
        FrameClock(24, split_wait=1)
    clock = FrameClock(24, split_wait=True)
    assert clock.wait(0) == 0
    with pytest.raises(InterruptedError):
        clock.wait(1)
    assert clock.wait(1) == now == 41_666_666
    assert waits == [31_249_999] * 5 + [41_666_666]
    now = 124_900_000
    assert clock.wait(2) == 83_333_333
    assert clock.wait(3) == now == 125_000_000
    assert waits[6:] == [100_000]


def _trace(schedule=None):
    # 2 Hz. The second commit misses only because of the previous observation.
    host, worker = [], []

    def span(log, label, start, end):
        log.extend([("begin", label, start * 10**6, 0), ("end", label, end * 10**6, 0)])

    span(host, "archive", 0, 2450)
    span(host, "publish", 2300, 2400)
    for start, ack, done in schedule or [(100, 800, 900), (900, 1200, 1210),
                                         (1210, 1610, 1650), (1650, 2150, 2160)]:
        span(host, "frame", start, done)
        span(host, "wait_guarded", start + 10, ack - 10)
        span(host, "observation", ack - 5, done - 1)
        span(worker, "transaction", start + 5, start + 10)
        span(worker, "preprocess", start + 13, start + 15)
        span(worker, "forward", start + 20, ack - 40)
        span(worker, "postprocess", ack - 39, ack - 36)
        span(worker, "model_check", ack - 34, ack - 25)
        span(worker, "transaction", ack - 24, ack - 19)
        span(worker, "publish", ack - 18, ack)
        span(worker, "transaction", ack - 15, ack - 2)
    host.sort(key=lambda e: e[2])
    worker.sort(key=lambda e: e[2])
    return host, worker, [t * 10**6 for t in (100, 600, 1100, 1600)]


def test_backlog_keeps_cold_start_and_excludes_archive_receipt():
    report = deadline_report(*_trace(), hz=2)
    expected = [700, 600, 510, 550]
    ack = report["confirmation"]
    assert ack["latency_ns"]["sum"] == sum(expected) * 10**6
    assert ack["late"] == ack["longest_late"] == 4
    assert ack["late_own"] == 2  # 501 ms from the last observation, including frame teardown
    assert ack["late_inherited"] == 2
    assert ack["worst_window"] == dict(first=1, intervals=2, elapsed_ns=950_000_000)
    assert report["backlog_ns"]["sum"] == (299 + 109 + 49) * 10**6
    assert sum(report["first_ns"].values()) == 799_000_000
    assert report["first_ns"]["forward"] == 640_000_000
    assert report["subsequent_ns"]["forward"]["p50"] == 340_000_000
    assert report["to_archive_confirmation_ns"] == 241_000_000
    assert report["after_archive_confirmation_ns"] == 50_000_000
    assert report["archive_wall_ns"] == 2_450_000_000
    assert report["observation_before_commit_ns"]["sum"] == 20_000_000


def test_exact_deadline_and_debt_reset():
    trace = _trace([(100, 600, 700), (700, 950, 1000),
                    (1100, 1400, 1490), (1600, 2100, 2150)])
    report = deadline_report(*trace, hz=2)
    assert report["confirmation"]["longest_late"] == 0
    assert report["observation"]["longest_late"] == 1
    assert report["observation"]["late"] == 2
    assert report["backlog_ns"]["sum"] == 99_000_000


def test_pair_cpu_at_wall_peak_not_at_cpu_peak():
    host, worker, ticks = _trace()
    # Most CPU is spent after the slowest forward.
    host[-1] = (*host[-1][:3], 800)
    worker = [(op, name, t, 3 if t < 10**9 else 700) for op, name, t, _ in worker]
    legacy = pressure_report(host, worker, ticks, hz=2)
    assert legacy["forward"]["peak"] == dict(frame=0, wall_ns=640_000_000, process_cpu_ns=0)
    assert legacy["forward"]["process_cpu_ns"]["max"] == 697
    assert set(legacy["receipt"]) == {"total"}
    side = [(0, *e[:3], i + 1) for i, e in enumerate(worker)]
    report = pressure_report(host, worker, ticks, hz=2, worker_thread=side)
    assert report["forward"]["peak"]["thread_cpu_ns"] == 1
    assert report["publish"]["peak"]["thread_cpu_ns"] == 3
    assert report["publication"]["total"]["peak"]["thread_cpu_ns"] == 1
    for bad in (side[:-1], side[::-1], [side[0], (*side[1][:4], 0), *side[2:]],
                [(1, *side[0][1:]), *side[1:]],
                [(*side[0][:4], True), *side[1:]], [(*side[0][:3], 0, 1), *side[1:]]):
        with pytest.raises(ValueError):
            pressure_report(host, worker, ticks, hz=2, worker_thread=bad)


def test_reject_incomplete_failed_or_misaligned_streams():
    host, worker, ticks = _trace()
    no_check = [e for e in worker if e[1] != "model_check"]
    early = [(*e[:2], 90_000_000, 0) if i == 0 else e for i, e in enumerate(worker)]
    missing = [e for e in host if e[1] != "publish"]
    premature = [(op, name, 200_000_000 if name == "wait_guarded" and op == "end"
                  and t < 900_000_000 else t, cpu) for op, name, t, cpu in host]
    failed = [*worker[:-1], ("error", *worker[-1][1:])]
    for args in [(host, no_check, ticks), (host, early, ticks), (missing, worker, ticks),
                 (host, failed, ticks), (host, worker, ticks[:-1]), (host[:-1], worker, ticks),
                 (host, worker, [ticks[0], True, *ticks[2:]]),
                 (host, worker, [t - 1 for t in ticks]), (premature, worker, ticks)]:
        with pytest.raises(ValueError):
            deadline_report(*args, hz=2)


def test_real_archive_probes_reconcile_with_generated_frames(tmp_path, monkeypatch):
    _, profile = fixture(tmp_path)
    frames = [Frame(0, i * 24) for i in range(3)]
    pixels = tuple(sha256(cv2.rotate(f.pixels, cv2.ROTATE_90_CLOCKWISE)).hexdigest() for f in frames)
    args = dict(attempt="2"*64, revision="a"*40, decoder_version="fixture")
    candidate = Candidate(detection.MODEL_ID, coreml=ml.Program("a"*64, "fixture", ()),
                          frame_plan=frame_plan_digest(profile, pixels, **args),
                          overlap=True, overlap_delivery=True)
    owner = Authority(tmp_path / "log", tmp_path / "anchor", now=lambda: 1)
    grant = owner.grant(owner.provision(), candidate, expires_ns=10)

    def init(self, path, settings, program):
        self.settings, self._program, self.load_wall_seconds = settings, program, 0.
        ml._session(None, None)

    monkeypatch.setattr(ml, "_session", lambda *_: None)
    monkeypatch.setattr(ml.CoreMLDetector, "__init__", init)
    monkeypatch.setattr(ml.CoreMLDetector, "_forward", lambda *_: None)
    monkeypatch.setattr(ml.CoreMLDetector, "recheck", lambda *_: None)
    monkeypatch.setattr(detection, "decode_output", lambda *_: (bottle(),))
    clock = None
    ticks = []

    def decode():
        nonlocal clock
        clock = FrameClock(24, split_wait=True)
        yield from frames

    def release(i):
        ticks.append(clock.wait(i))

    threads, opencl = cv2.getNumThreads(), cv2.ocl.useOpenCL()
    try:
        with instrument(detail=True) as trace:
            assert run_local_archive(
                tmp_path, profile, owner, grant, candidate, tmp_path / "unused",
                opener(decode(), []), **args, frame_pixels=pixels, wait_grid=release,
                permitted=lambda: True, witness_sink=lambda seal: None)
    finally:
        cv2.setNumThreads(threads)
        cv2.ocl.setUseOpenCL(opencl)
    report = deadline_report(trace.events, trace.worker_events, ticks, hz=24)
    costs = pressure_report(trace.events, trace.worker_events, ticks, hz=24,
                            worker_thread=trace.worker_thread)
    for stage in ("admission", "receipt", "publication"):
        for clock in ("wall_ns", "process_cpu_ns", "thread_cpu_ns"):
            total = costs[stage]["total"][clock]
            assert total["n"] == 3
            assert total["sum"] == sum(costs[stage][s][clock]["sum"]
                                       for s in ("enter", "body", "commit_close"))
    assert costs["model_check"]["wall_ns"]["sum"] == (
        report["first_ns"]["recheck"] + report["subsequent_ns"]["recheck"]["sum"])
    incomplete = list(trace.worker_events)
    incomplete.pop(next(i for i, mark in enumerate(incomplete) if mark[1] == "transaction_body"))
    with pytest.raises(ValueError):
        pressure_report(trace.events, incomplete, ticks, hz=24)
    assert summarize(trace.events)["ort_session"]["wall_ns"]["n"] == 1
    assert report["confirmation"]["worst_window"] is None
    for label, stream, key in [("publish", trace.worker_events, "confirmation"),
                               ("observation", trace.events, "observation")]:
        ends = [t for op, name, t, _ in stream if name == label and op == "end"]
        assert report[key]["latency_ns"]["sum"] == sum(ends) - sum(ticks)
    work = sum(report["first_ns"].values()) + sum(s["sum"] for s in report["subsequent_ns"].values())
    assert work + report["backlog_ns"]["sum"] == report["observation"]["latency_ns"]["sum"]
