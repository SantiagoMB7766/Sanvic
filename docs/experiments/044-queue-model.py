"""Offline integer-time model of nonpreemptive inference; not a runtime scheduler."""

import json
from collections.abc import Sequence

POLICIES = ("no_pending", "keep_first", "keep_latest")


def simulate(
    arrivals: Sequence[tuple[int, int]], horizon: int, policy: str, freshness: int
) -> dict:
    """Arrivals are (capture time, service duration) in integer milliseconds.

    Complete and promote pending work before admitting an arrival at the same
    time. Observe [0, horizon); completion at horizon counts, arrivals do not.
    Track all offered jobs, including replaced, rejected and censored jobs.
    """
    if type(horizon) is not int or horizon <= 0:
        raise ValueError("horizon must be a positive integer")
    if type(freshness) is not int or freshness < 0 or policy not in POLICIES:
        raise ValueError("invalid freshness or policy")
    previous = -1
    for timestamp, duration in arrivals:
        if (
            type(timestamp) is not int or type(duration) is not int
            or not previous < timestamp < horizon or duration <= 0
        ):
            raise ValueError("strictly increasing in-horizon arrivals and positive durations required")
        previous = timestamp

    records = []
    busy = pending = None
    peak = 0
    latest = None
    cursor = known = fresh = area2 = 0

    def account(until):
        nonlocal cursor, known, fresh, area2
        if latest is not None:
            length = until - cursor
            known += length
            fresh += max(0, min(until, latest + freshness) - cursor)
            # Twice the integral of age, exact for integer endpoints.
            area2 += length * (cursor + until - 2 * latest)
        cursor = until

    def start(index, now):
        nonlocal busy
        record = records[index]
        record["start"] = now
        record["finish"] = now + record["service"]
        record["status"] = "in_flight"
        busy = index

    def drain(until):
        nonlocal busy, pending, latest
        while busy is not None and records[busy]["finish"] <= until:
            record = records[busy]
            now = record["finish"]
            account(now)
            latest = record["arrival"]
            record["status"] = "completed"
            busy = None
            if pending is not None:
                index, pending = pending, None
                start(index, now)

    for timestamp, duration in arrivals:
        drain(timestamp)
        index = len(records)
        records.append({"arrival": timestamp, "service": duration, "status": "offered"})
        if busy is None:
            start(index, timestamp)
        elif policy == "no_pending" or (policy == "keep_first" and pending is not None):
            records[index]["status"] = "rejected"
        else:
            if pending is not None:
                records[pending]["status"] = "replaced"
            pending = index
            records[index]["status"] = "pending"
        peak = max(peak, int(busy is not None) + int(pending is not None))

    drain(horizon)
    account(horizon)
    counts = {status: 0 for status in ("completed", "rejected", "replaced", "in_flight", "pending")}
    for record in records:
        counts[record["status"]] += 1
    return {
        "policy": policy, "offered": len(records), "counts": counts,
        "peak_resident_jobs": peak, "known_ms": known, "fresh_ms": fresh,
        "unknown_ms": horizon - known, "stale_ms": known - fresh,
        "age_integral_twice_ms2": area2,
        "mean_age_when_known_ms": area2 / (2 * known) if known else None,
        "records": records,
    }


def scenarios():
    """Illustrative durations, not measured traces or predictions of physical FPS."""
    return {
        "base_1fps_505ms": [(t, 505) for t in range(0, 10000, 1000)],
        "burst_5fps_505ms": [(t, 505) for t in range(0, 10000, 200)],
        "burst_5fps_272ms": [(t, 272) for t in range(0, 10000, 200)],
        "burst_with_stalls": [(t, 2000 if i % 7 == 0 else 272) for i, t in enumerate(range(0, 10000, 200))],
    }


def main():
    for name, arrivals in scenarios().items():
        for policy in POLICIES:
            report = simulate(arrivals, 10000, policy, 1000)
            del report["records"]
            print(json.dumps({"scenario": name, **report}, allow_nan=False))


if __name__ == "__main__":
    main()
