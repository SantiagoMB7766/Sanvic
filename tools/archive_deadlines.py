"""Reconcile paced, overlapping Core ML traces with per-frame publication.

This is a diagnostic on clock readings, not an attestation of the inputs
or receipts. The two event streams are never concatenated as serial costs.
"""
from itertools import groupby
from statistics import pstdev
from typing import Sequence

from tools.archive_cost import Event, ThreadMark, cadence, distribution, summarize

_SECOND = 1_000_000_000


def _stats(ns: Sequence[int]) -> dict:
    return {**distribution(ns), "stddev": pstdev(ns)}


def _deadlines(report: dict, ticks: Sequence[int], ends: list[int], starts: list[int], hz: int) -> dict:
    work = [end - start for end, start in zip(ends, starts, strict=True)]
    late = [(end - tick) * hz > _SECOND for end, tick in zip(ends, ticks, strict=True)]
    own = sum(value * hz > _SECOND for value in work)
    longest = max((sum(group) for flag, group in groupby(late) if flag), default=0)
    # One second of nominal intervals requires hz + 1 acknowledgements.
    worst = None
    if len(ends) > hz:
        index = max(range(len(ends) - hz), key=lambda i: ends[i + hz] - ends[i])
        worst = dict(first=index, intervals=hz, elapsed_ns=ends[index + hz] - ends[index])
    return dict(**report, work_ns=_stats(work), late_own=own,
                late_inherited=report["late"] - own, longest_late=longest,
                worst_window=worst)


def _pairs(events: Sequence[Event], label: str, count: int) -> list[tuple[int, int]]:
    marks = [i for i, e in enumerate(events) if e[1] == label]
    if len(marks) != count * 2 or any(
        events[j][0] != ("end" if i % 2 else "begin") for i, j in enumerate(marks)
    ):
        raise ValueError(f"Unexpected {label} spans")
    return list(zip(marks[::2], marks[1::2]))


def _spans(events: Sequence[Event], label: str, count: int) -> list[tuple[int, int]]:
    return [(events[a][2], events[b][2]) for a, b in _pairs(events, label, count)]


def pressure_report(events: Sequence[Event], worker: Sequence[Event],
                    releases: Sequence[int], *, hz: int,
                    worker_thread: Sequence[ThreadMark] | None = None) -> dict:
    """Locate worker wall peaks and pair each with CPU from the *same* interval.

    Process CPU includes concurrent work. Optional thread CPU measures only
    the executing thread. Clocks are sampled sequentially; neither
    difference identifies an I/O stall or a particular scheduling decision.
    """
    deadline_report(events, worker, releases, hz=hz)
    if worker_thread is not None:
        previous: dict[int, int] = {}
        stack: list[int] = []
        for mark, side in zip(worker, worker_thread, strict=True):
            lane, op, label, wall, cpu = side
            if ((op, label, wall) != tuple(mark[:3]) or type(wall) is not int
                    or type(lane) is not int or lane < 0
                    or type(cpu) is not int or cpu < previous.get(lane, 0)):
                raise ValueError("Inconsistent worker thread clock")
            # The publisher can be a separate thread. Its CPU clock is
            # unrelated to the detector's, even on adjacent wall marks.
            if stack and stack[-1] != lane:
                raise ValueError("Worker changed inside a stage")
            if op == "begin":
                stack.append(lane)
            else:
                stack.pop()
            previous[lane] = cpu

    def paired(spans: list[tuple[int, int]]) -> dict:
        series = {
            "wall_ns": [worker[b][2] - worker[a][2] for a, b in spans],
            "process_cpu_ns": [worker[b][3] - worker[a][3] for a, b in spans],
        }
        if worker_thread is not None:
            series["thread_cpu_ns"] = [worker_thread[b][4] - worker_thread[a][4]
                                       for a, b in spans]
        ix = max(range(len(spans)), key=series["wall_ns"].__getitem__)
        peak = {key: values[ix] for key, values in series.items()}
        return {"peak": dict(frame=ix, **peak),
                **{key: distribution(values) for key, values in series.items()}}

    count = len(releases)
    result = {name: paired(_pairs(worker, name, count))
              for name in ("forward", "model_check", "publish")}
    tx = _pairs(worker, "transaction", 3 * count)
    bodies = _pairs(worker, "transaction_body", 3 * count) if any(
        e[1] == "transaction_body" for e in worker
    ) else None
    for i, phase in enumerate(("admission", "receipt", "publication")):
        spans = tx[i::3]
        item = {"total": paired(spans)}
        if bodies is not None:
            body = bodies[i::3]
            edges = [(a, b, c, d) for (a, d), (b, c) in zip(spans, body, strict=True)]
            if any(not a < b < c < d for a, b, c, d in edges):
                raise ValueError("Transaction body outside its transaction")
            item.update(enter=paired([(a, b) for a, b, _, _ in edges]),
                        body=paired(body),
                        commit_close=paired([(c, d) for _, _, c, d in edges]))
        result[phase] = item
    return result


def deadline_report(events: Sequence[Event], worker: Sequence[Event],
                    releases: Sequence[int], *, hz: int) -> dict:
    """Return wall-time components, backlog and deadline misses for one file.

    Use Trace.events and Trace.worker_events after leaving instrument().
    Requires a complete paced file with one guarded forward, model recheck,
    publication and observation per release. The archive publication stays
    outside the cadence series. All input clocks are integer nanoseconds.
    """
    host = summarize(events)
    # Worker calls are serialized by the one-in-flight policy, but can
    # overlap the host. Enclose them in the same bounds to validate nesting.
    summarize([events[0], *worker, events[-1]])
    n = len(releases)
    publications = _spans(worker, "publish", n)
    commits = [end for _, end in publications]
    confirmation = cadence(releases, commits, hz=hz)
    frames = _spans(events, "frame", n)
    waits = _spans(events, "wait_guarded", n)
    observations = _spans(events, "observation", n)
    observed = [end for _, end in observations]
    observation = cadence(releases, observed, hz=hz)
    (final_start, final_end), = _spans(events, "publish", 1)
    if frames[0][0] > releases[0] or final_start < frames[-1][1]:
        raise ValueError("Invalid archive boundaries")

    pre = _spans(worker, "preprocess", n)
    forward = _spans(worker, "forward", n)
    post = _spans(worker, "postprocess", n)
    checks = _spans(worker, "model_check", n)
    transactions = _spans(worker, "transaction", 3 * n)
    starts = []
    rows = []
    waiting = []
    for i, tick in enumerate(releases):
        begin, end = frames[i]
        start = max(tick, observed[i - 1]) if i else tick
        admit, receipt, publish = transactions[3*i:3*i + 3]
        marks = (begin, *admit, *pre[i], *forward[i], *post[i], *checks[i],
                 *receipt, publications[i][0], *publish, commits[i], observed[i], end)
        if (marks != tuple(sorted(marks)) or admit[0] < start
                or not begin <= waits[i][0] <= waits[i][1] <= observations[i][0]
                or waits[i][1] < receipt[1]
                or (i and begin < frames[i - 1][1])):
            raise ValueError("Inconsistent archive frame timeline")
        starts.append(start)
        # The observer enters *before* acknowledge() joins the publisher.
        # Its return, not its entry, must follow the guarded publication.
        waiting.append(max(0, commits[i] - observations[i][0]))
        # Partition at the worker barriers, not by adding inclusive probes.
        # The tail includes only tracking/observation still unpaid at commit.
        rows.append(dict(entry=admit[0] - start, admission=pre[i][0] - admit[0],
                         prepare=forward[i][0] - pre[i][0],
                         forward=forward[i][1] - forward[i][0],
                         post=checks[i][0] - forward[i][1],
                         recheck=checks[i][1] - checks[i][0],
                         receipt=publications[i][0] - checks[i][1],
                         publish=commits[i] - publications[i][0],
                         tail=observed[i] - commits[i]))

    return dict(archive_wall_ns=host["archive"]["wall_ns"]["sum"],
                host_process_cpu_ns=host["archive"]["cpu_ns"]["sum"],
                before_first_tick_ns=releases[0] - events[0][2],
                to_archive_confirmation_ns=final_end - observed[-1],
                after_archive_confirmation_ns=events[-1][2] - final_end,
                first_ns=rows[0],
                subsequent_ns={k: _stats([r[k] for r in rows[1:]]) for k in rows[0]},
                backlog_ns=_stats([s - t for s, t in zip(starts, releases, strict=True)]),
                observation_before_commit_ns=_stats(waiting),
                confirmation=_deadlines(confirmation, releases, commits, starts, hz),
                observation=_deadlines(observation, releases, observed, starts, hz))
