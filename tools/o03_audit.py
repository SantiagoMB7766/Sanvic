"""Read-only O03-r1 contrast. Standard library only, no producer imports."""
import argparse
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import median

MODEL = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
RECIPE = "da31db3dfe0a64ddd8aa363ccdb46def216e6a2ec9b8d2e2991fd894ed8c7313"
# MOV, sequence of working BGR digests, drawing agenda. Independent of the run being read.
PINS = {
    "A": ("85ef3666124470f51e43e095250cc0509e4ba5db1b5d84fdd4f44a8dbd7af7eb",
          "36950dd2c3a2fe701f86ef4581689160858386a1b78000faef4124865e2501e9",
          "bbc9e2248bef2f658f52773ee9a32ed17bd35928aa057245440c77c60cd84629"),
    "B": ("262bebd3ae1bbb29ec7ab1a7a184f2ca15cecee3d36604b5552b8c666b2d3c4f",
          "965c87f133060e6e1ec1a5b2acefeadb8aff85ce51daf56bf40fa088feca6243",
          "c9e34dd682b76097abd13b2ec39c54d56b69cc9dedaa4b05316e53fdeca04264"),
    "C": ("4b73217f978b15696dd4c0c812c374976e52f1b2e7224f71edb18bca59da13e2",
          "8e0602ff22e12f5589914d8e2ce998d84109ae7fc3782fcd37320550b9a8f90c",
          "76b25cdd1535b0bb8a35e67db0fb144374b3f0efac1fe31b5f2dd32ed6a164d1"),
}
NS = 10**9


def _bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _seal(value):
    return sha256(_bytes(value)).hexdigest()


def _require(ok, field):
    if not ok:
        raise ValueError(f"O03 mismatch: {field}")


def _load(path):
    raw = path.read_bytes()
    value = json.loads(raw)
    _require(_bytes(value) == raw, path.name)
    return value


def _db(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def _evidence(folder, clip, env, run):
    with _db(folder / "journal.db") as db, _db(folder / "anchor.db") as anchor:
        for connection in (db, anchor):
            _require(connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "SQLite")
        (key, raw), = db.execute("SELECT attempt,payload FROM local_delivery")
        (body,), = db.execute("SELECT body FROM authority")
        (stamp,), = anchor.execute("SELECT seal FROM anchor")
        receipts = db.execute("SELECT attempt,generation,result FROM receipts ORDER BY rowid").fetchall()
    doc = json.loads(raw)
    _require(raw == _bytes(doc) and _seal(doc) == run["payload"], "payload")
    _require(isinstance(doc, dict) and set(doc) == {"header", "frames", "closure"}, "payload structure")
    h, rows, end = doc["header"], doc["frames"], doc["closure"]
    grant, attempt = run["grant"], run["attempt"]
    domain = grant["domain"]
    _require(key == "delivery:" + attempt and h["attempt"] == attempt and
             re.fullmatch("[0-9a-f]{64}", attempt) and re.fullmatch("[0-9a-f]{32}", domain), "attempt")
    _require(grant == dict(domain=domain, generation=1, phase="active", recipe=RECIPE,
                           model=MODEL, expires_ns=grant["expires_ns"], retired=[], reason=""), "grant")
    m = h["model"]
    _require(m == dict(backend="opencv_cpu", domain=domain, generation=1, input_size=[640, 640],
                       load_wall_seconds=m["load_wall_seconds"], model_id="opencv-zoo-yolox-s-2022nov",
                       model_sha256=MODEL, model_size_bytes=35858002, recipe=RECIPE, score_calibrated=False,
                       settings=dict(max_detections=50, nms_iou=.5, pre_nms_top_k=300, score_threshold=.4)),
             "model")
    _require(h["revision"] == env["revision"]["sha"] and all(h[k] == env[k] for k in
             ("machine", "system", "python", "numpy", "opencv", "threads", "opencl")), "environment")
    _require(h["clip"] == clip and h["kind"] == "visual-observations/v1" and h["media"] == PINS[clip][0]
             and h["archives"] == [PINS[clip][2], "f3d08ed4a85b6b7170a929fb02529e78bc610afe1658b2b6977ee6d0494e1d8e",
                                   "c327027b6e86a7b985149d076129ad21dcab7776aa43d40b479efbddde70f515"]
             and h["seed"] == [96, 88, 134, 130] and h["grid"] == h["working"] == [240, 180]
             and h["coded"] == [180, 240] and h["rotation"] == -90 and h["ticks_per_second"] == 600
             and h["pyav"] == "19.1.0" and h["decoder"] == "pyav_native_pts_bgr24_clockwise_opencv_resize"
             and h["boundary_mm"] == 302.5 and h["max_span_ns"] == 2*NS and h["uncertainty_mm"] == 0
             and h["tracking"] == dict(max_cycle_px=1., max_displacement_px=48., max_gap_ns=80_000_000,
                                       max_residual_px=1.5, min_ncc=.72, min_separation=.08), "profile")
    _require(len(rows) == 64 and _seal([r["pixels"] for r in rows]) == PINS[clip][1], "pixels")
    native = sha256()
    expected = []
    for i, row in enumerate(rows):
        ns, pts = i * 40_000_000, i * 24
        _require((row["index"], row["ns"], row["pts"]) == (i, ns, pts), f"frame {i}")
        det = row["detections"]
        missing = clip == "B" and i == 63
        _require(type(det) is list and len(det) == int(not missing), f"calls {i}")
        for d in det:
            x, y, u, v = d["box_xyxy"]
            _require(d["label"] == "bottle" and d["class_id"] == 39 and .4 <= d["score"] <= 1
                     and 0 <= x < u <= 240 and 0 <= y < v <= 180, f"detection {i}")
        arms = []
        for name in ("baseline", "hybrid"):
            a = row[name]
            coord = a["coordinate_mm"]
            _require(a["index"] == i and a["timestamp_ns"] == ns and
                     ((a["segment"] is None and coord is None) if missing else
                      (a["segment"] == 1 and len(coord) == 2 and coord[0] <= coord[1] < 302.5)),
                     f"{name} {i}")
            arms.append([a["segment"], coord])
        values = [[d["class_id"], d["label"], d["score"], *d["box_xyxy"]] for d in det]
        native.update(_bytes([i, pts, ns, row["pixels"], values, *arms]))
        token = _seal([h["kind"], domain, 1, attempt, h["media"], i, pts, row["pixels"]])
        expected.append((token, 1, _seal([domain, RECIPE, det])))
    expected.append((key, 1, _seal(doc)))
    _require(receipts == expected, "receipts")
    chain = ""
    for item in expected:
        chain = _seal([chain, *item])
    record = json.loads(body)
    _require(record["count"] == 65 and record["chain"] == chain and stamp == _seal(body)
             and run["begin"] <= record["clock"] <= run["end"] < grant["expires_ns"]
             and record["state"] == dict(domain=domain, expires_ns=0, generation=3, model="", phase="idle",
                                         reason="", recipe="", retired=[MODEL]), "chain/retirement")
    _require(_load(folder / "seal.json") == dict(attempt=attempt, header=_seal(h),
             closure=_seal(end), native=native.hexdigest()), "witness")
    lost = clip == "B"
    last = 62 if lost else 63
    arm = dict(ambiguous=0, bracket=None, covered_ns=last*40_000_000, observed=last+1, samples=64,
               span_ns=2_520_000_000, outcome="abstain" if lost else "no_crossing",
               reason="discontinuous_clip" if lost else "constant_definite_side")
    support = dict(closed_at=63 if lost else None, first=0, first_ns=0, last=last,
                   last_ns=last*40_000_000, reason="lost" if lost else "eof", segment=1)
    _require(end == dict(physical="abstain", physical_reason="missing_external_evidence", eof=True,
                         detector_calls=64, baseline=arm, hybrid=arm, hybrid_support=[support]), "closure")
    return rows, end


def _timing(run):
    events = run["events"]
    stages = defaultdict(list)
    stack = []
    wall = cpu = 0
    for kind, name, tick, charge in events:
        _require(tick >= wall and charge >= cpu, "clock")
        wall, cpu = tick, charge
        if kind == "begin":
            stack.append((name, tick))
        else:
            label, begin = stack.pop()
            _require(label == name and kind == "end", "trace")
            stages[name].append((begin, tick))
    _require(not stack and events[0][1] == events[-1][1] == "archive", "trace root")
    for name in ("archive", "publish", "capture", "delivery", "model_load", "source_close"):
        _require(len(stages[name]) == 1, name)
    for name in ("frame", "preprocess", "forward", "postprocess", "guarded", "observation"):
        _require(len(stages[name]) == 64, name)
    _require(len(stages["tracking"]) == 128 and len(stages["verify"]) == 2, "tracking/verify")
    start, ack = run["start"], run["ack"]
    close = stages["source_close"][0][1]
    _require(events[0][2] <= start <= stages["capture"][0][0] <= close <=
             stages["publish"][0][0] <= stages["publish"][0][1] <= ack <= wall, "publication")
    used = cpu - events[0][3] + run["reader_cpu"]
    elapsed = ack - start
    _require(0 < elapsed <= 67 * NS and ack - close <= 2 * NS and
             run["reader_cpu"] > 0 and 0 < used <= 2 * elapsed, "time/CPU")
    peak = prior = reader = 0
    for a, b, host, child in run["samples"]:
        _require(prior <= a <= b and host > 0 and child >= 0, "RSS sample")
        prior = b
        reader = max(reader, child)
        peak = max(peak, host + child)
    _require(reader > 0 and peak <= 2**31 and 0 < run["rss"] <= 2**31
             and run["handles"] > 0, "memory/handles")
    return dict(wall=elapsed, cpu=used, close=ack-close, peak=peak, rss=run["rss"],
                handles=run["handles"], frames=[b-a for a, b in stages["frame"]],
                forward=sum(b-a for a, b in stages["forward"]))


def audit(root: Path, revision: str, *, sustained: bool) -> tuple[dict, dict]:
    """Rebuild the schedule, inspect all commits and derive cost from raw clocks."""
    plan, end = _load(root / "plan.json"), _load(root / "end.json")
    env = plan["environment"]
    _require(set(plan) == {"protocol", "environment", "psutil", "memory", "sustained", "files",
                           "model", "pid"} and plan["protocol"] == "O03-r1" and plan["model"] == MODEL
             and plan["sustained"] is sustained and plan["psutil"] == "7.2.2"
             and plan["files"] == {k: v[0] for k, v in PINS.items()}, "protocol")
    _require(re.fullmatch("[0-9a-f]{40}", revision) and env["revision"] ==
             dict(sha=revision, tracked_changes=False, untracked_files=False) and
             env["threads"] == 1 and env["opencl"] is False and env["numpy"] == "2.5.5"
             and env["opencv"] == "4.14.0" and env["python"].startswith("3.12."), "revision/environment")
    for clip, pins in PINS.items():
        path = root / (clip + ".mov")
        _require(path.stat().st_size == 8295144 and sha256(path.read_bytes()).hexdigest() == pins[0], clip)
    n = end["rounds"]
    _require(type(n) is int and (6 <= n <= 120 if sustained else n == 1), "rounds")
    order = [f"{i:03}{c}" for i in range(n) for c in ("ABC", "BCA", "CAB")[i % 3]]
    _require({p.name for p in root.iterdir() if p.is_dir()} == set(order), "file set")
    control, domains, attempts, stats = {}, set(), set(), []
    prior = end["start"]
    for name in order:
        folder, clip = root / name, name[-1]
        run = _load(folder / "run.json")
        _require(run["pid"] == plan["pid"] and run["clip"] == clip and run["start"] >= prior,
                 "custodian/order")
        prior = run["ack"]
        domains.add(run["grant"]["domain"])
        attempts.add(run["attempt"])
        result = _evidence(folder, clip, env, run)
        _require(_bytes(result) == _bytes(control.setdefault(clip, result)), "local stability")
        stats.append(_timing(run))
    _require(len(domains) == len(attempts) == 3*n and prior <= end["end"] <= end["start"] + 2400*NS,
             "unique/elapsed")
    rounds = [sum(z["wall"] for z in stats[i:i+3]) for i in range(0, len(stats), 3)]
    total = sum(rounds)
    _require(end["processing"] == total, "processing")
    rss = [z["rss"] for z in stats]
    ratio = delta = None
    if sustained:
        _require(total >= 1800*NS and (n == 6 or sum(rounds[:-1]) < 1800*NS), "duration")
        ratio = median(rounds[-3:]) / median(rounds[:3])
        delta = (median(rss[-9:]) - median(rss[:9])) / 2**20
        _require(ratio <= 1.25 and delta <= 64, "drift")
    latency = sorted(v / 1e6 for z in stats for v in z["frames"])
    report = dict(environment=env, seconds=total/NS, supervisor_s=(end["end"]-end["start"])/NS,
                  calls=len(latency), deliveries=len(stats), receipts=len(stats)*65,
                  fps=len(latency)*NS/total, cpu_percent=100*sum(z["cpu"] for z in stats)/total,
                  forward_percent=100*sum(z["forward"] for z in stats)/total,
                  frame_ms={p: latency[math.ceil(len(latency)*p/100)-1] for p in (50, 95, 99, 100)},
                  max_close_ms=max(z["close"] for z in stats)/1e6,
                  peak_mib=max(z["peak"] for z in stats)/2**20, rss_mib=[v/2**20 for v in rss],
                  round_s=[v/NS for v in rounds], ratio=ratio, growth_mib=delta,
                  handles=[z["handles"] for z in stats])
    return report, control


def _iou(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    areas = sum((x[2]-x[0])*(x[3]-x[1]) for x in (a, b))
    return width * height / (areas - width * height)


def compare(reference: dict, other: dict) -> dict:
    """Only coordinates and original confidence can differ. No user-supplied tolerance."""
    scores, boxes, overlaps, projections = [], [], [], []
    for k in "ABC":
        rows, closure = reference[k]
        peers, decision = other[k]
        _require(_bytes(closure) == _bytes(decision) and len(rows) == len(peers) == 64, k + ".closure")
        for i, (a, b) in enumerate(zip(rows, peers)):
            path = f"{k}[{i}]"
            for name in ("index", "pts", "ns", "pixels"):
                _require(a[name] == b[name], path + "." + name)
            for name in ("baseline", "hybrid"):
                x, y = a[name], b[name]
                _require(all(x[f] == y[f] for f in ("index", "timestamp_ns", "segment")), path + "." + name)
                u, v = x["coordinate_mm"], y["coordinate_mm"]
                _require((u is None) == (v is None), path + ".support")
                if u is not None:
                    diff = max(abs(p-q) for p, q in zip(u, v, strict=True))
                    _require(diff <= .01, path + "." + name + ".coordinate_mm")
                    projections.append(diff)
            for x, y in zip(a["detections"], b["detections"], strict=True):
                _require((x["class_id"], x["label"]) == (y["class_id"], y["label"]), path + ".class")
                score = abs(x["score"] - y["score"])
                u, v = x["box_xyxy"], y["box_xyxy"]
                box = max(abs(p-q) for p, q in zip(u, v, strict=True))
                overlap = _iou(u, v)
                _require(score <= .0001, path + ".score")
                _require(box <= .01 and overlap >= .999, path + ".box")
                scores.append(score)
                boxes.append(box)
                overlaps.append(overlap)
    return dict(pairs=len(scores), max_score=max(scores), max_px=max(boxes), min_iou=min(overlaps),
                max_mm=max(projections), different_scores=sum(v != 0 for v in scores),
                different_boxes=sum(v != 0 for v in boxes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("revision")
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--target-revision", required=True)
    args = parser.parse_args()
    base, control = audit(args.reference, args.revision, sustained=False)
    result = {"reference": base, "targets": []}
    for path in args.runs:
        report, sample = audit(path, args.target_revision, sustained=True)
        _require(report["environment"]["system"] != base["environment"]["system"], "same OS")
        report["differences"] = compare(control, sample)
        result["targets"].append(report)
    print(json.dumps(dict(result, protocol="O03-r1", passed=True), allow_nan=False))
