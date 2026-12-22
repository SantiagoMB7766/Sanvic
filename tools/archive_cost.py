"""Opt-in probes for one synchronous, dedicated local archive worker.

Enter ``instrument`` once around run_local_archive. The caller still owns
admission, the isolated decoder, resource limits and both custody channels.
Only clock readings and fixed stage labels are collected here.
"""
from bisect import bisect_right
from collections import defaultdict
from contextlib import ExitStack, contextmanager
from functools import wraps
from math import ceil
from threading import get_ident
from time import perf_counter_ns, process_time_ns, sleep, thread_time_ns
from typing import Iterator, Sequence
from unittest.mock import patch

from sanvic import detection, detector_lifecycle as lifecycle, nanodet
from tools import visual_crossing_lab as lab
from tools import visual_delivery as delivery

# Enter/leave, stage, monotonic wall ns, process CPU ns. No cross-process
# nesting: a decoder can execute concurrently with the host's forward.
Event = tuple[str, str, int, int]
# Local lane number, then an event with thread CPU instead of process CPU.
ThreadMark = tuple[int, str, str, int, int]
_NS = 1_000_000_000


class FrameClock:
    """Virtual release gate for a pre-authorized local file, not a PTS resampler.

    Construct at decode start. The single reader may prepare one frame ahead;
    call wait exactly once before yielding it, never reset on a late frame.
    """

    def __init__(self, hz: int, *, split_wait: bool = False) -> None:
        if type(hz) is not int or not 1 <= hz <= 1000 or type(split_wait) is not bool:
            raise ValueError("Invalid archive cadence")
        self._hz = hz
        self._split_wait = split_wait
        self._start = perf_counter_ns()
        self._next = 0

    def wait(self, index: int) -> int:
        if type(index) is not int or index != self._next:
            raise ValueError("Unexpected release index")
        due = self._start + index * _NS // self._hz
        splits = 0
        while (remaining := due - perf_counter_ns()) > 0:
            # A single long sleep can return several ms late. Leave some
            # slack for that overshoot, never spin or advance the timeline.
            if self._split_wait and splits < 4 and remaining > 500_000:
                remaining = 3 * remaining // 4
                splits += 1
            sleep(remaining / _NS)
        self._next += 1
        return due


def cadence(releases: Sequence[int], commits: Sequence[int], *, hz: int) -> dict:
    """Account for each individual receipt, including cold start and backlog.

    Outstanding = virtual releases minus completed commits, not worker queue
    occupancy. At coincident timestamps count the commit before the next tick.
    """
    if (type(hz) is not int or not 1 <= hz <= 1000 or len(releases) < 2
            or len(commits) != len(releases)):
        raise ValueError("Incomplete cadence trace")
    latency, jitter = [], []
    peak = 0
    for i, (due, end) in enumerate(zip(releases, commits)):
        if (type(due) is not int or type(end) is not int or not 0 <= due <= end
                or due != releases[0] + i * _NS // hz or (i and end < commits[i-1])):
            raise ValueError("Invalid release or acknowledgement clock")
        latency.append(end - due)
        if i:
            jitter.append(abs(latency[-1] - latency[-2]))
        peak = max(peak, i + 1 - bisect_right(commits, due, hi=i))
    return dict(latency_ns=distribution(latency), jitter_ns=distribution(jitter),
                late=sum(t * hz > _NS for t in latency), peak_outstanding=peak,
                drift_ns=latency[-1] - latency[0], final_ns=latency[-1])


def resident(samples: Sequence[tuple[int, int, int, int]]) -> dict[str, int]:
    """(start ns, end ns, host bytes, reader bytes); zero when reader absent."""
    previous = host_peak = reader_peak = joint_peak = skew = gap = 0
    for start, end, host, reader in samples:
        if (any(type(v) is not int for v in (start, end, host, reader))
                or not previous <= start <= end or host <= 0 or reader < 0):
            raise ValueError("Invalid RSS sample")
        if previous:
            gap = max(gap, start - previous)
        previous = end
        skew = max(skew, end - start)
        host_peak = max(host_peak, host)
        reader_peak = max(reader_peak, reader)
        joint_peak = max(joint_peak, host + reader)
    if not reader_peak:
        raise ValueError("Missing simultaneous reader observations")
    return dict(n=len(samples), host=host_peak, reader=reader_peak, simultaneous=joint_peak,
                max_skew_ns=skew, max_gap_ns=gap)


def distribution(values: Sequence[int]) -> dict[str, int]:
    """Empirical nearest ranks, no interpolation or implied tail precision."""
    data = sorted(values)
    if not data or any(type(v) is not int or v < 0 for v in data):
        raise ValueError("Expected nonnegative integer observations")
    return {"n": len(data), "sum": sum(data), "max": data[-1],
            **{f"p{q}": data[ceil(len(data) * q / 100) - 1] for q in (50, 90, 95, 99)}}


def summarize(events: Sequence[Event]) -> dict:
    """Validate a single completed call and reconcile inclusive and own costs."""
    stack = []
    stages = defaultdict(lambda: defaultdict(list))
    last_wall = last_cpu = 0
    for action, name, wall, cpu in events:
        if (type(wall) is not int or type(cpu) is not int or wall < last_wall or cpu < last_cpu
                or not isinstance(name, str) or not name):
            raise ValueError("Invalid archive clock or label")
        if stack:
            stack[-1][3] += wall - last_wall
            stack[-1][4] += cpu - last_cpu
        last_wall, last_cpu = wall, cpu
        if action == "begin":
            if (not stack and stages) or (not stack) != (name == "archive"):
                raise ValueError("Expected one archive root")
            stack.append([name, wall, cpu, 0, 0])
        elif action == "end" and stack and stack[-1][0] == name:
            _, start, initial, own_wall, own_cpu = stack.pop()
            stage = stages[name]
            stage["wall_ns"].append(wall - start)
            stage["cpu_ns"].append(cpu - initial)
            stage["own_wall_ns"].append(own_wall)
            stage["own_cpu_ns"].append(own_cpu)
        else:
            raise ValueError("Unpaired or failed archive stage")
    if stack or not stages:
        raise ValueError("Incomplete archive")
    return {name: {metric: distribution(series) for metric, series in group.items()}
            for name, group in stages.items()}


class Trace:
    """Process-local event stream; failed attempts cannot become samples."""

    def __init__(self, *, detail: bool = False) -> None:
        self.events: list[Event] = []
        self.worker_events: list[Event] = []
        # Sidecar aligned by action, label and wall mark. Process CPU stays
        # in the original streams, including on older serialized traces.
        self.worker_thread: list[ThreadMark] | None = [] if detail else None
        self._lanes: dict[int, int] = {}
        self._owner = get_ident()
        self.overlap = False

    @contextmanager
    def span(self, name: str) -> Iterator[None]:
        # A concurrent forward is not nested inside the baseline tracker.
        # Only the main archive root measures aggregate process CPU.
        events = self.events if get_ident() == self._owner else self.worker_events
        if self.overlap and events is self.events and name in ("read_transform", "guarded"):
            name = "wait_" + name
        events.append(("begin", name, perf_counter_ns(), process_time_ns()))
        thread_marks = self.worker_thread if events is self.worker_events else None
        if thread_marks is not None:
            lane = self._lanes.setdefault(get_ident(), len(self._lanes))
            thread_marks.append((lane, "begin", name, events[-1][2], thread_time_ns()))
        try:
            yield
        except BaseException:
            events.append(("error", name, perf_counter_ns(), process_time_ns()))
            raise
        else:
            events.append(("end", name, perf_counter_ns(), process_time_ns()))
        finally:
            if thread_marks is not None:
                action, _, wall, _ = events[-1]
                thread_marks.append((lane, action, name, wall, thread_time_ns()))

    def timed(self, name, function):
        @wraps(function)
        def call(*args, **kwargs):
            with self.span(name):
                return function(*args, **kwargs)
        return call


@contextmanager
def instrument(*, detail: bool = False) -> Iterator[Trace]:
    """Temporary process-wide wrappers. No other work may run in this process.

    Detail adds nested load and postprocessing costs. Keep it off for
    comparisons with the original probe budget.
    """
    from sanvic import coreml_detector
    from sanvic.coreml_detector import CoreMLDetector

    trace = Trace(detail=detail)
    with ExitStack() as stack:
        def replace(target, attr, wrapper):
            stack.enter_context(patch.object(target, attr, wrapper))

        def probe(target, attr, label):
            replace(target, attr, trace.timed(label, getattr(target, attr)))

        def adapter(cls, module):
            init = cls.__init__

            def load(self, *args, **kwargs):
                with trace.span("model_load"):
                    init(self, *args, **kwargs)
                self._net = TimedNet(self._net)

            replace(cls, "__init__", load)
            probe(cls, "detect", "adapter")
            probe(module, "prepare_input", "preprocess")
            probe(module, "decode_output", "postprocess")

        class TimedNet:
            def __init__(self, net):
                self.setInput = trace.timed("set_input", net.setInput)
                self.forward = trace.timed("forward", net.forward)

        checked = lab._checked_frames
        run = delivery.run_archive
        encode = delivery._encode
        transaction = lifecycle.Authority._transaction

        @contextmanager
        def persist(owner):
            with trace.span("transaction"):
                with transaction(owner) as db:
                    if detail:
                        with trace.span("transaction_body"):
                            yield db
                    else:
                        yield db

        def frames(*args, **kwargs):
            iterator = checked(*args, **kwargs)
            # Include retrieval/transform in each frame, never charge the
            # final exhaustion check as an extra frame.
            expected_ns = args[2]
            for _ in expected_ns:
                with trace.span("frame"):
                    with trace.span("read_transform"):
                        row = next(iterator, None)
                        if row is None:
                            raise ValueError("Incomplete native video agenda")
                    yield row
            with trace.span("source_close"):
                if next(iterator, None) is not None:
                    raise ValueError("Unexpected trailing frame")

        def archive(*args, observe, **kwargs):
            trace.overlap = kwargs.get("overlap_permitted") is not None
            return run(*args, observe=trace.timed("observation", observe), **kwargs)

        def serialize(data):
            if type(data) is dict and "frames" in data:
                with trace.span("serialize"):
                    return encode(data)
            return encode(data)

        adapter(detection.YoloXDetector, detection)
        adapter(nanodet.NanoDetDetector, nanodet)
        probe(CoreMLDetector, "__init__", "model_load")
        probe(CoreMLDetector, "detect", "adapter")
        probe(CoreMLDetector, "_forward", "forward")
        probe(CoreMLDetector, "recheck", "model_check")
        if detail:
            probe(coreml_detector, "_session", "ort_session")
            probe(coreml_detector, "_snapshot", "cache_read")
            probe(coreml_detector, "_digest", "cache_digest")
            probe(detection, "_verified_model_bytes", "model_read")
            probe(detection, "_rank_candidates", "rank")
            probe(detection, "_nms", "nms")
        replace(lab, "_checked_frames", frames)
        replace(delivery, "run_archive", archive)
        replace(delivery, "_encode", serialize)
        replace(lifecycle.Authority, "_transaction", persist)
        probe(lab._VisualArm, "observe", "tracking")
        probe(lab._MeasuredDetector, "detect", "guarded")
        probe(lifecycle, "_recheck_model", "model_check")
        probe(lifecycle.Authority, "publish", "publish")
        probe(delivery, "verify", "verify")
        probe(delivery, "deliver_guarded", "delivery")
        probe(delivery, "capture_guarded", "capture")
        with trace.span("archive"):
            yield trace
