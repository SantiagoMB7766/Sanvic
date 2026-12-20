"""Bounded single-worker measurements. Only trusted, spawn-safe in-process adapters."""

from contextlib import ExitStack
from dataclasses import dataclass
import multiprocessing
from pathlib import Path
import platform
import shutil
from time import monotonic_ns, perf_counter_ns, process_time_ns
from typing import Callable, ContextManager

from tools.aorus_stage_lab import Timing
from tools.physical_host_preflight import process_memory
from tools.support_provenance import Run


@dataclass(frozen=True)
class Budget:
    seconds: int
    cpu_seconds: int
    peak_bytes: int
    free_bytes: int
    sample_ms: int
    stall_ms: int
    max_frames: int

    def __post_init__(self) -> None:
        if (any(type(n) is not int or not 1 <= n < 2**63 for n in vars(self).values())
                or not 10 <= self.sample_ms < self.stall_ms <= self.seconds*1000
                or self.max_frames > 100_000):
            raise ValueError("Invalid resource or sampling budget")


_STAGES = ("load", "decode", "tracking", "extraction", "classification",
           "production", "persistence", "presentation", "close", "frame")
Step = Callable[[dict[str, Timing]], None]
Factory = Callable[[Run], ContextManager[Step]]


def _measure(pipe, run: Run, factory: Factory, budget: Budget) -> None:
    """Worker reports timings only. Adapter must be serial and own no children."""
    try:
        stages = {k: Timing() for k in _STAGES}
        start, cpu = perf_counter_ns(), process_time_ns()
        last = monotonic_ns()
        samples = overhead = 0

        def checkpoint() -> None:
            nonlocal last, samples, overhead
            tick = monotonic_ns()
            peak = process_memory()["peak_resident_bytes"]
            if peak is None or peak > budget.peak_bytes:
                raise MemoryError
            if process_time_ns() - cpu > budget.cpu_seconds*10**9:
                raise TimeoutError
            pipe.send(("sample", None))
            samples += 1
            last = monotonic_ns()
            overhead += last - tick

        checkpoint()
        stack = ExitStack()
        step = stages["load"].run(lambda: stack.enter_context(factory(run)))
        try:
            checkpoint()
            for _ in range(budget.max_frames):
                stages["frame"].run(lambda: step(stages))
                if monotonic_ns()-last >= budget.sample_ms*10**6:
                    checkpoint()
        except BaseException as error:
            stack.__exit__(type(error), error, error.__traceback__)
            raise
        finally:
            stages["close"].run(stack.close)
        checkpoint()
        elapsed = perf_counter_ns()-start
        if elapsed <= 0:
            raise RuntimeError("Timer resolution insufficient")
        measured_cpu = process_time_ns()-cpu
        report = {k: timing.report() if timing.wall else None for k, timing in stages.items()}
        pipe.send(("complete", dict(
            run=run.seal, system=platform.system(), python=platform.python_version(),
            frames=budget.max_frames, wall_ns=elapsed, cpu_ns=measured_cpu, samples=samples,
            checkpoint_wall_ns=overhead, process_memory=process_memory(), stages=report,
            fps_including_load_close=budget.max_frames*10**9/elapsed,
        )))
    except MemoryError:
        pipe.send(("memory_unavailable_or_exceeded", None))
    except TimeoutError:
        pipe.send(("cpu_or_worker_timeout", None))
    except Exception:
        pipe.send(("worker_unavailable", None))
    finally:
        pipe.close()


def measure(
    run: Run, *, approved_seal: str, permitted: Callable[[], bool], factory: Factory,
    budget: Budget, work: Path,
) -> dict:
    """One bounded run. Parent owns wall/stall/permit checks and reaps on every exit.

    CPU and process high-water RSS are sampled, not OS quotas. No paths, model
    selection, commands, credentials or inputs are accepted from the network.
    """
    def check() -> None:
        if approved_seal != run.seal or permitted() is not True:
            raise PermissionError("Grant unavailable")
        if shutil.disk_usage(work).free < budget.free_bytes:
            raise OSError("Insufficient free space")

    check()
    ctx = multiprocessing.get_context("spawn")
    receive, send = ctx.Pipe(duplex=False)
    child = ctx.Process(target=_measure, args=(send, run, factory, budget), daemon=True)
    start = heartbeat = monotonic_ns()
    stop = start + budget.seconds*10**9
    try:
        child.start()
        send.close()
        while True:
            check()
            remaining = min(stop, heartbeat+budget.stall_ms*10**6)-monotonic_ns()
            if remaining <= 0:
                raise TimeoutError("Wall or stall budget exceeded")
            if not receive.poll(min(remaining/10**9, budget.sample_ms/1000)):
                continue
            try:
                state, report = receive.recv()
            except EOFError:
                raise RuntimeError("Worker exited without a report") from None
            now = monotonic_ns()
            if now > min(stop, heartbeat+budget.stall_ms*10**6):
                raise TimeoutError("Late worker response")
            if state == "sample":
                heartbeat = now
                continue
            if state != "complete":
                raise RuntimeError(state)
            child.join(min((stop-now)/10**9, budget.stall_ms/1000))
            check()
            if child.exitcode != 0 or monotonic_ns() > stop:
                raise RuntimeError("Worker shutdown failed")
            report["parent_elapsed_ns"] = monotonic_ns()-start
            return report
    finally:
        receive.close()
        send.close()
        if child.pid is not None:
            if child.is_alive():
                child.kill()
            child.join(2)
            if child.is_alive():
                raise RuntimeError("Worker not reaped")
        child.close()


def cost_delta(left: Run, right: Run, baseline: dict, candidate: dict) -> dict:
    """Single paired difference, not a population estimate or quality judgement."""
    if (left.differences(right) != ("profile",)
            or (baseline["run"], candidate["run"]) != (left.seal, right.seal)
            or any(baseline[k] != candidate[k] for k in ("system", "python", "frames"))
            or baseline["process_memory"]["method"] != candidate["process_memory"]["method"]):
        raise ValueError("Unpaired cost measurements")
    result = {k: candidate[k]-baseline[k] for k in ("wall_ns", "cpu_ns", "parent_elapsed_ns")}
    result["peak_bytes"] = (candidate["process_memory"]["peak_resident_bytes"]
                            - baseline["process_memory"]["peak_resident_bytes"])
    result["frame_p95_ns"] = None
    a, b = (r["stages"]["frame"]["wall_ns"]["p95"] for r in (baseline, candidate))
    if a is not None and b is not None:
        result["frame_p95_ns"] = b-a
    return result
