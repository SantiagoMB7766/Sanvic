"""Per-counter bracket unions for an already validated Windows trace."""

import argparse
from hashlib import sha256
import json
from pathlib import Path


def coverage(trace: dict) -> dict:
    """Linear in assigned intervals per counter. No interpolation over missing values."""
    samples = trace["samples"]
    blocks = trace["blocks"]
    duration = sum(b["end_ns"] - b["start_ns"] for b in blocks)
    if duration <= 0:
        raise ValueError("No measured duration")
    result = {}
    for key in trace["counter_add_status"]:
        total = count = assigned = 0
        rows = []
        for block in blocks:
            end = block["start_ns"]
            covered = valid = 0
            indices = block["interval_sample_indices"]
            for i in indices:
                if samples[i]["values"][key] is None:
                    continue
                left = samples[i - 1]["collect_start_ns"]
                right = samples[i]["collect_end_ns"]
                covered += max(0, right - max(left, end))
                end = max(end, right)
                valid += 1
            total += covered
            count += valid
            assigned += len(indices)
            rows.append(dict(block=block["block"], valid=valid, missing=len(indices) - valid,
                             covered_ns=covered, duration_ns=block["end_ns"] - block["start_ns"]))
        result[key] = dict(valid=count, missing=assigned - count, covered_ns=total,
                           fraction=total / duration, blocks=rows)
    return dict(duration_ns=duration, counters=result)


def main():
    from tools.detector_soak_trace_review import _read, _review

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("soak", type=Path)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    raw, soak = _read(args.soak)
    trace_bytes, trace = _read(args.trace)
    digest = sha256(raw).hexdigest()
    _review(soak, trace, digest)
    print(json.dumps(dict(soak_sha256=digest, trace_sha256=sha256(trace_bytes).hexdigest(),
                          **coverage(trace)), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
