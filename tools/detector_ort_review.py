"""Read-only comparison of trusted local Aorus reports. No inference or installation."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from statistics import mean, median, pstdev


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _unique(items):
    result = dict(items)
    _check(len(items) == len(result), "Duplicate JSON key")
    return result


def _read(path):
    with path.open("rb") as stream:
        raw = stream.read(1024**2 + 1)
    _check(len(raw) <= 1024**2, "Oversized diagnostic")
    value = json.loads(raw, object_pairs_hook=_unique)
    json.dumps(value, allow_nan=False)
    return sha256(raw).hexdigest(), value


def _uint(v):
    return type(v) is int and 0 <= v < 2**63


def _hash(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{64}", v)


def _summary(group, cuda, counts):
    rows = group["rows"]
    _check(len(rows) == 12 and group["stable"] is True, "Incomplete or unstable run")
    keys = ["preprocess_ns", "backend_ns", "postprocess_ns", "total_ns", "forward_ns", "cpu_ns"]
    transfers = ["upload_bind_ns", "download_ns"]
    for i, row in enumerate(rows):
        cycle, index = divmod(i, 3)
        _check(_uint(row["cycle"]) and row["cycle"] == cycle and _uint(row["index"])
               and row["index"] == index and row["warmup"] is (cycle == 0)
               and _uint(row["detections"]) and row["detections"] == counts[index]
               and row["matches_probe"] is True and _hash(row["output_sha256"])
               and row["output_sha256"] == rows[index]["output_sha256"], "Output drift or order")
        _check(all(_uint(row[k]) for k in keys) and row["total_ns"] > 0
               and sum(row[k] for k in keys[:3]) == row["total_ns"], "Invalid timing")
        _check(all((_uint(row[k]) if cuda else row[k] is None) for k in transfers)
               and row["forward_ns"] + sum(row[k] or 0 for k in transfers) <= row["backend_ns"],
               "Invalid backend brackets")
    for key in ("memory_before", "memory_after"):
        memory = group[key]
        if memory["status"] == "available":
            _check(memory["method"] == "win32_working_set"
                   and _uint(memory["current_resident_bytes"])
                   and _uint(memory["peak_resident_bytes"])
                   and memory["peak_resident_bytes"] >= memory["current_resident_bytes"],
                   "Invalid Windows memory sample")
        else:
            _check(memory["status"] == "unavailable", "Unknown memory status")
    measured = rows[3:]
    ms = [r["total_ns"]/1e6 for r in measured]
    return dict(n=len(ms), mean_ms=mean(ms), median_ms=median(ms), sd_ms=pstdev(ms),
                min_ms=min(ms), max_ms=max(ms), serial_rate=1000/mean(ms),
                phase_ms={k[:-3]: mean(r[k] for r in measured)/1e6
                          for k in keys + (transfers if cuda else [])},
                cpu_all_zero=all(r["cpu_ns"] == 0 for r in measured),
                memory_before=group["memory_before"], memory_after=group["memory_after"])


def _detections(frame):
    values = frame["ort_detections"]
    counts = frame["counts"]
    _check(len(counts) == 2 and all(_uint(c) and c <= 50 for c in counts)
           and len(values) == counts[1] and _uint(frame["threshold_flips"])
           and frame["threshold_flips"] <= 8400 and type(frame["same_class_order"]) is bool,
           "Invalid detection counts")
    _check(type(frame["raw_max_abs"]) in (int, float) and frame["raw_max_abs"] >= 0
           and type(frame["exact_detections"]) is bool, "Invalid numerical comparison")
    for item in values:
        box = item["box_xyxy"]
        _check(_uint(item["class_id"]) and item["class_id"] < 80 and len(box) == 4
               and all(type(v) in (float, int) and isfinite(v) for v in [*box, item["score"]])
               and 0 <= item["score"] <= 1 and box[0] <= box[2] and box[1] <= box[3],
               "Invalid detection")
    for key in ("positional_score_deltas", "positional_box_max_abs"):
        _check(len(frame[key]) == min(counts) and all(type(v) in (float, int) and v >= 0
               for v in frame[key]), "Invalid positional differences")
    return values


def review(folder: Path, model_sha256: str):
    hashes, data = {}, {}
    for key in ("environment", "status", "cpu", "cuda"):
        hashes[key], data[key] = _read(folder / (key + ".json"))
    env = data["environment"]
    rev = env["revision"]
    _check(_hash(model_sha256) and env["model_sha256"] == model_sha256
           and re.fullmatch("[0-9a-f]{40}", rev["sha"]) and rev["tracked_changes"] is False
           and rev["untracked_files"] is False, "Unverified model or checkout")
    result = dict(sha256=hashes, revision=rev["sha"], equivalence_validated=False)
    for name in ("cpu", "cuda"):
        status, report = data["status"][name], data[name]
        expected = name.upper() + "ExecutionProvider"
        _check(hashes[name] == status["sha256"], "Report digest mismatch")
        placement = report["placement"]
        events = placement["kernel_events"]
        _check(_uint(status["exit_code"]) and status["exit_code"] == 0
               and report["revision"] == rev
               and report["model_sha256"] == model_sha256 and report["profiling_enabled"] is True
               and report["ort"] == env["packages"]["onnxruntime-gpu"] == "1.22.0"
               and report["numpy"] == env["packages"]["numpy"] == "2.5.5"
               and report["opencv"] == "4.14.0" and env["packages"]["opencv-python"] == "4.14.0.94",
               "Incompatible run")
        _check(report["requested"] == expected and placement["other_providers"] == []
               and set(events) == {expected} and _uint(events[expected]) and events[expected],
               "Missing or mixed placement")
        frames = report["frames"]
        inputs = [f["input_sha256"] for f in frames]
        _check(len(inputs) == len(set(inputs)) == 3 and all(map(_hash, inputs))
               and inputs == status["inputs"] == data["status"]["cpu"]["inputs"], "Input mismatch")
        for frame in frames:
            _detections(frame)
        stats = {k: _summary(report["timing"][k], name == "cuda" and k == "ort",
                             [f["counts"][i] for f in frames])
                 for i, k in enumerate(("opencv", "ort"))}
        result[name] = dict(events=events, **stats,
                            raw_max_abs_vs_opencv=max(f["raw_max_abs"] for f in frames),
                            exact_frames=sum(f["exact_detections"] for f in frames),
                            max_box_delta_vs_opencv=max((x for f in frames for x in
                                                         f["positional_box_max_abs"]), default=None),
                            max_score_delta_vs_opencv=max((x for f in frames for x in
                                                           f["positional_score_deltas"]), default=None),
                            speedup_vs_opencv=stats["opencv"]["mean_ms"]/stats["ort"]["mean_ms"],
                            flips=sum(f["threshold_flips"] for f in frames),
                            same_order=all(f["same_class_order"] for f in frames))
    for backend in ("opencv", "ort"):
        first, second = [data[k]["timing"][backend]["rows"] for k in ("cpu", "cuda")]
        result[backend + "_equal_output_rows"] = sum(
            a["output_sha256"] == b["output_sha256"] for a, b in zip(first, second, strict=True))
    result["cpu_cuda"] = []
    for a, b in zip(data["cpu"]["frames"], data["cuda"]["frames"], strict=True):
        left, right = a["ort_detections"], b["ort_detections"]
        pairs = list(zip(left, right))
        result["cpu_cuda"].append(dict(
            counts=[len(left), len(right)],
            ordered_classes=[[x["class_id"] for x in group] for group in (left, right)],
            max_score_delta=max((abs(x["score"]-y["score"]) for x, y in pairs), default=None),
            max_box_delta=max((abs(i-j) for x, y in pairs for i, j in
                               zip(x["box_xyxy"], y["box_xyxy"], strict=True)), default=None)))
    return result


def main():
    from sanvic.detection import MODEL_SHA256

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.folder, MODEL_SHA256), indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, OSError, RecursionError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
