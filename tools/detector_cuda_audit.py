"""Read-only consistency audit of the opt-in CUDA replay report (not attestation)."""

import argparse
from hashlib import sha256
import json
from math import ceil, isclose, isfinite
from pathlib import Path
import re
from statistics import median

PERIOD_NS = 40_000_000
BLOCK = 250
MIB = 2**20
MAX_BYTES = 2**21


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, low=0):
    return type(value) is int and value >= low


def number(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0


def summary(row, count):
    require(integer(row["n"], 1) and row["n"] == count, "Invalid summary count")
    require(all(number(row[k]) for k in ("mean", "median", "p95", "maximum")),
            "Invalid summary time")
    require(row["median"] <= row["p95"] <= row["maximum"]
            and row["mean"] <= row["maximum"], "Invalid summary ordering")


def late_bounds(row):
    """Bounds from nearest-rank p95 and maximum, never an invented count."""
    return _above_bounds(row, PERIOD_NS)


def _above_bounds(row, threshold):
    count = row["n"]
    rank = (95*count+99)//100
    if row["maximum"] <= threshold:
        return 0, 0
    if row["p95"] <= threshold:
        return 1, count-rank
    return count-rank+1, count


def _audit_wait(flow, n):
    """Check necessary conditions only. Summaries cannot recover frame order."""
    row = flow["wait_diagnostic"]
    counts = ("service_late", "carried_late", "additional_late", "early_starts",
              "longest_streak", "over_two_periods", "over_three_periods")
    times = ("carried_ns", "additional_ns", "response_p99_ns", "response_p999_ns")
    require(flow["paced"] is True and type(row) is dict
            and all(integer(row.get(k)) and row[k] <= n for k in counts)
            and all(integer(row.get(k)) and row[k] < 2**64 for k in times),
            "Invalid wait diagnostic")
    late = flow["late_frames"]
    require(row["service_late"] + row["carried_late"] + row["additional_late"] == late,
            "Inconsistent late partition")
    # At most n-late+1 disjoint runs, including the two ends of the stream.
    require(row["longest_streak"] <= late <= row["longest_streak"]*(n-late+1),
            "Impossible late streak")
    stages = flow["stage_ns"]
    wait = stages["queue_wait"]
    summary(wait, n)
    total = row["carried_ns"] + row["additional_ns"]
    require(isclose(total/n, wait["mean"], rel_tol=0, abs_tol=1)
            and isclose(stages["service"]["mean"]+wait["mean"], stages["response"]["mean"],
                        rel_tol=1e-14, abs_tol=1)
            and row["carried_late"] <= row["carried_ns"]
            and row["additional_late"] <= row["additional_ns"],
            "Inconsistent queue accounting")
    bounds = [late_bounds(block) for block in flow["service_blocks_ns"]]
    require(sum(lo for lo, _ in bounds) <= row["service_late"] <= sum(hi for _, hi in bounds),
            "Inconsistent service late count")

    response = stages["response"]
    p99, p999 = row["response_p99_ns"], row["response_p999_ns"]
    require(response["p95"] <= p99 <= p999 <= response["maximum"]
            and late >= row["over_two_periods"] >= row["over_three_periods"],
            "Invalid response tail")
    # The kth ordered value exceeds t iff strictly more than n-k exceed t.
    ranks = (((95*n+99)//100, response["p95"]), ((99*n+99)//100, p99),
             ((999*n+999)//1000, p999), (n, response["maximum"]))
    for (i, a), (j, b) in zip(ranks, ranks[1:]):
        require(i != j or a == b, "Different values at equal ranks")
    for periods, count in enumerate((late, row["over_two_periods"], row["over_three_periods"]), 1):
        threshold = periods*PERIOD_NS
        if periods > 1:
            bounds = [_above_bounds(block, threshold) for block in flow["response_blocks_ns"]]
            require(sum(lo for lo, _ in bounds) <= count <= sum(hi for _, hi in bounds),
                    "Tail count outside block bounds")
        require(all((value > threshold) == (count > n-rank) for rank, value in ranks),
                "Inconsistent response ranks")


def audit(report):
    flow = report["flow"]
    seconds = flow["seconds"]
    require(integer(seconds, 1) and seconds <= 1800, "Invalid duration")
    n = seconds*25
    engine, session, evaluation = (flow[k] for k in ("engine", "session", "evaluation"))
    require(all(integer(x) and x == n for x in
                (engine["input_frames"], engine["sampled_frames"],
                 session["frames_inferred"], evaluation["frames_evaluated"])),
            "Frame accounting mismatch")
    require(integer(session["retained_frames"]) and integer(session["evicted_frames"])
            and session["retained_frames"] <= 16
            and session["retained_frames"] + session["evicted_frames"] == n,
            "Retention accounting mismatch")
    require(integer(flow["timing_payload_bytes"])
            and flow["timing_payload_bytes"] == n*11*8, "Timing payload mismatch")
    blocks, services, responses = (flow[k] for k in
                                   ("blocks", "service_blocks_ns", "response_blocks_ns"))
    require(len(blocks) == len(services) == len(responses) == ceil(n/BLOCK),
            "Block count mismatch")
    require(integer(flow["wall_ns"], 1) and integer(flow["cpu_ns"]), "Invalid clock")
    require(type(flow["paced"]) is bool, "Invalid pacing flag")
    full, rss, late_min, late_max, elapsed = [], [], 0, 0, 0
    for i, (block, service, response) in enumerate(zip(blocks, services, responses, strict=True)):
        start = i*BLOCK
        count = min(BLOCK, n-start)
        require(integer(block["first_frame"]) and block["first_frame"] == start
                and integer(block["frames"]) and block["frames"] == count,
                "Block frame range mismatch")
        end = block["elapsed_ns"]
        require(integer(end, 1) and elapsed < end <= flow["wall_ns"], "Invalid block clock")
        elapsed = end
        digest = block["output_sha256"]
        require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest),
                "Invalid output digest")
        summary(service, count)
        summary(response, count)
        require(all(response[k] >= service[k] for k in ("mean", "median", "p95", "maximum")),
                "Response shorter than service")
        lo, hi = late_bounds(response)
        late_min += lo
        late_max += hi
        memory = block["memory"]
        value = None if memory is None else memory["current_resident_bytes"]
        if value is not None:
            require(memory["status"] == "available" and integer(value, 1),
                    "Invalid resident memory")
        rss.append(value)
        if count == BLOCK:
            full.append(digest)
    agreement = None if len(full) < 2 else len(set(full)) == 1
    require(flow["deterministic_full_blocks"] is agreement, "Digest agreement mismatch")
    for key, rows in (("service", services), ("response", responses)):
        total = flow["stage_ns"][key]
        summary(total, n)
        require(isclose(sum(x["mean"]*x["n"] for x in rows)/n, total["mean"],
                        rel_tol=0, abs_tol=1), "Global mean mismatch")
        require(max(x["maximum"] for x in rows) == total["maximum"], "Global maximum mismatch")
    late = flow["late_frames"]
    lo, hi = late_bounds(flow["stage_ns"]["response"])
    require(integer(late) and max(lo, late_min) <= late <= min(hi, late_max),
            "Late-frame count incompatible with summaries")

    if "wait_diagnostic" in flow:
        _audit_wait(flow, n)

    def end_medians(values):
        if len(values) < 12:
            return None
        first, last = values[:6], values[-6:]
        if any(x is None for x in first + last):
            return None
        return [median(first), median(last)]

    complete = len(full)
    return dict(frames=n, full_blocks=complete, deterministic_full_blocks=agreement,
                wall_seconds=flow["wall_ns"]/1e9, paced=flow["paced"],
                observed_fps=n/(flow["wall_ns"]/1e9),
                cpu_core_equivalent=flow["cpu_ns"]/flow["wall_ns"],
                late_frames=late, late_fraction=late/n,
                late_bounds_from_blocks=[late_min, late_max],
                response_p95_ms=flow["stage_ns"]["response"]["p95"]/1e6,
                response_max_ms=flow["stage_ns"]["response"]["maximum"]/1e6,
                blocks_p95_over_period=sum(x["p95"] > PERIOD_NS for x in responses),
                first_last_six_response_p95_ms=end_medians(
                    [x["p95"]/1e6 for x in responses[:complete]]),
                first_last_six_service_p95_ms=end_medians(
                    [x["p95"]/1e6 for x in services[:complete]]),
                first_last_six_resident_mib=end_medians(
                    [None if x is None else x/MIB for x in rss[:complete]]))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    with args.report.open("rb") as stream:
        raw = stream.read(MAX_BYTES+1)
    require(len(raw) <= MAX_BYTES, "Report too large")
    report = json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    result = audit(report)
    print(json.dumps(dict(source_sha256=sha256(raw).hexdigest(), **result),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
