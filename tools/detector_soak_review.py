"""Recompute both local #403 summaries and locate slow blocks without model access."""

import argparse
import json
from math import isfinite
from pathlib import Path
from statistics import median

from tools.detector_soak_summary import compare_soaks


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON key")
    return result


def _finite(value: str) -> float:
    number = float(value)
    if not isfinite(number):
        raise ValueError("Nonfinite soak measurement")
    return number


def read_report(path: Path | str, *, limit: int = 1024**2) -> dict:
    """Load one bounded report, rejecting ambiguous values at every depth."""
    if type(limit) is not int or not 0 < limit <= 4 * 1024**2:
        raise ValueError("Invalid soak report budget")
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Oversized soak report")
    try:
        report = json.loads(raw, object_pairs_hook=_unique,
                            parse_constant=_finite, parse_float=_finite)
    except RecursionError:
        raise ValueError("Excessive report nesting") from None
    if type(report) is not dict:
        raise ValueError("Expected a soak report object")
    return report


def _canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def _timing(rows):
    # Descriptive, not an acceptance threshold. Never trim slow observations.
    means = [1000 * r["inference_wall_seconds"] / r["forwards"] for r in rows]
    center = median(means)
    if center <= 0:
        raise ValueError("Unmeasurable median")
    spans = []
    elapsed = slow = 0
    for i, (row, latency) in enumerate(zip(rows, means, strict=True)):
        start = elapsed
        elapsed += row["wall_ns"]
        if latency <= 1.5 * center:
            continue
        slow += row["inference_wall_seconds"]
        if not spans or spans[-1]["last"] != i - 1:
            spans.append(dict(first=i, start_s=start / 1e9))
        spans[-1].update(last=i, end_s=elapsed / 1e9)
    return dict(
        median_ms=center,
        max_ms=max(means),
        spans=spans,
        slow_inference_share=slow / sum(r["inference_wall_seconds"] for r in rows),
    )


def review(directory: Path) -> dict:
    """Check internal consistency only. A matching summary does not prove provenance."""
    baseline = None
    for blocks, cycles in ((3, 2), (60, 20)):
        pair = [
            read_report(directory / f"{name}-{blocks}.json")
            for name in ("yolox-s", "nanodet")
        ]
        results = compare_soaks(*pair)
        first = pair[0]
        if (
            len(first["blocks"]) != blocks
            or first["cycles_per_block"] != cycles
            or first["retention"] != 16
        ):
            raise ValueError("Unexpected pair budget")
        signature = _canonical(
            [first[k] for k in ("revision", "environment", "inputs_sha256")]
        )
        if baseline is not None and signature != baseline:
            raise ValueError("Mixed short and extended reports")
        baseline = signature
        expected = dict(
            revision=first["revision"]["sha"],
            environment=first["environment"],
            blocks=blocks,
            results=results,
        )
        if _canonical(expected) != _canonical(
            read_report(directory / f"summary-{blocks}.json")
        ):
            raise ValueError("Summary differs from recomputed results")
    return {
        result["model_id"]: _timing(report["blocks"])
        for report, result in zip(pair, results, strict=True)
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    try:
        result = review(parser.parse_args().directory)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
