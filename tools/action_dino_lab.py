"""Private offline lift/place experiment. See docs/ACTION_DINO.md."""

import argparse
from collections import deque
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter, process_time

import numpy as np

from sanvic.action_producer import ActionCandidate, ActionProducer
from sanvic.offline_action_time import ActionTimeSettings
from sanvic.temporal import MAX_NS, Interval, ObservationRef
from tools.dinov2_lab import DinoV2Embedding

PROFILE = ActionTimeSettings(2, 0.70, 0.20, 200_000_000, 2, 250_000_000)
TARGETS = {"lift": 0, "place": 1, "idle": 2, "reach": 2, "slide": 2}
WINDOW = 5


def _ns(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        raise ValueError("Expected decimal ns")
    if int(value) > MAX_NS:
        raise ValueError("Timestamp out of range")
    return int(value)


def _fields(row: dict, keys: str) -> None:
    if not isinstance(row, dict) or set(row) != set(keys.split()):
        raise ValueError(f"Expected exactly: {keys}")


def _unique(items: list) -> dict:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON field")
    return result


def _boundary(previous: dict | None, frame: dict) -> str | None:
    if frame["edge"] != "covered":
        return frame["edge"]
    if previous is None:
        raise ValueError("First edge must be start")
    if frame["index"] != previous["index"] + 1:
        return "frame_omitted"
    if int(frame["pts"]) - int(previous["pts"]) > PROFILE.max_gap_ns:
        return "gap"
    return None


def inspect_clips(clips: list[dict], *, before_decode: bool = False) -> tuple[dict[str, set[str]], bool]:
    """Validate structure and report available support even for partial imports."""
    owners = {}
    seen = set()
    support = {"train": set(), "dev": set()}
    blind_window = False
    if not isinstance(clips, list) or not 1 <= len(clips) <= 64:
        raise ValueError("Expected 1..64 clips")
    for clip in clips:
        _fields(clip, "clip session group split permit duration frames")
        split = clip["split"]
        if split not in ("train", "dev", "test") or clip["permit"] != f"approved:{split}":
            raise ValueError("Missing approval for split")
        for key in ("clip", "session", "group"):
            value = clip[key]
            if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]{1,32}", value):
                raise ValueError("Expected opaque ID")
            if owners.setdefault((key, value), split) != split:
                raise ValueError("Split leakage")
        if clip["clip"] in seen:
            raise ValueError("Duplicate clip")
        seen.add(clip["clip"])
        duration = _ns(clip["duration"])
        if not isinstance(clip["frames"], list) or not 1 <= len(clip["frames"]) <= 256:
            raise ValueError("Expected 1..256 observations")
        previous = None
        length = 0
        for frame in clip["frames"]:
            keys = "index pts edge status"
            valid = isinstance(frame, dict) and frame.get("status") == "ok"
            if valid:
                keys += " height width" if before_decode else " sha256 height width"
                if split != "test":
                    keys += " target"
            _fields(frame, keys)
            pts = _ns(frame["pts"])
            ObservationRef(clip["session"], pts, frame["index"])
            if pts >= duration or (previous and (
                pts <= int(previous["pts"]) or frame["index"] <= previous["index"]
            )):
                raise ValueError("Invalid timeline")
            edges = ("covered", "cut", "reset", "uncovered") if previous else ("start",)
            if frame["edge"] not in edges:
                raise ValueError("Invalid edge")
            if _boundary(previous, frame) or not valid:
                length = 0
            previous = frame
            if not valid:
                if frame["status"] not in ("absent", "ambiguous", "occlusion", "error"):
                    raise ValueError("Invalid observation")
                continue
            if not before_decode:
                digest = frame["sha256"]
                if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                    raise ValueError("Invalid frame digest")
                if owners.setdefault(("frame", digest), split) != split:
                    raise ValueError("Split leakage")
            if any(type(frame[k]) is not int or not 16 <= frame[k] <= 1920
                   for k in ("width", "height")):
                raise ValueError("Invalid dimensions")
            length += 1
            if split == "test" and length >= WINDOW:
                blind_window = True
            if split != "test":
                if frame["target"] not in TARGETS:
                    raise ValueError("Unreviewed target")
                if length >= WINDOW:
                    support[split].add(frame["target"])
    return support, blind_window


def validate(clips: list[dict]) -> None:
    """Check all splits and usable support before opening any frame."""
    support, blind_window = inspect_clips(clips)
    for split, labels in support.items():
        if labels != TARGETS.keys():
            raise ValueError(f"{split} missing usable windows: {sorted(TARGETS.keys() - labels)}")
    if not blind_window:
        raise ValueError("Missing usable blind window")


def _pixels(root: Path, frame: dict) -> np.ndarray:
    size = frame["height"] * frame["width"] * 3
    with (root / (frame["sha256"] + ".bgr")).open("rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size or sha256(data).hexdigest() != frame["sha256"]:
        raise ValueError("Frame mismatch")
    return np.frombuffer(data, np.uint8).reshape(frame["height"], frame["width"], 3)


def _features(history: deque) -> np.ndarray:
    # One causal linear filter on ordered differences and the current appearance.
    return np.concatenate([history[-1], *np.diff(history, axis=0), [1.0]])


def _probabilities(x: np.ndarray, head: np.ndarray) -> np.ndarray:
    logits = x @ head
    exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)


def fit(samples: dict) -> np.ndarray:
    """Full-batch, zero-initialized class-balanced softmax; earliest best dev."""
    x, y = samples["train"]
    vx, vy = samples["dev"]
    weights = 1 / (3 * np.bincount(y)[y])
    target = np.eye(3)[y]
    head = np.zeros((x.shape[1], 3))
    best_loss = np.inf
    best = None
    for _ in range(100):
        error = (_probabilities(x, head) - target) * weights[:, None]
        head -= 0.5 * (x.T @ error + 0.001 * head)
        p = _probabilities(vx, head)[np.arange(len(vy)), vy]
        loss = -np.log(p.clip(1e-15)).mean()
        if loss < best_loss:
            best_loss, best = loss, head.copy()
    if best is None or not np.isfinite(best).all():
        raise ValueError("Invalid fit")
    return best


def _record(result) -> dict | None:
    if result is None:
        return None
    row = asdict(result)
    for ref in (row["run"]["action"]["first"], row["run"]["action"]["confirmation"],
                row["run"]["last"]):
        ref["timestamp_ns"] = str(ref["timestamp_ns"])
    row.pop("interval", None)
    row["end_ns"] = str(result.interval.end_ns) if isinstance(result, ActionCandidate) else None
    return row


def predict(clip: dict, extract, head: np.ndarray) -> list[dict]:
    """Keep per-PTS diagnostics, including discarded confirmations and EOF."""
    gate = ActionProducer(PROFILE, int(clip["duration"]))
    history = deque(maxlen=WINDOW)
    rows = []
    previous = None
    block = 0
    for frame in clip["frames"]:
        edge = _boundary(previous, frame)
        row = dict(index=frame["index"], pts=frame["pts"], boundary=edge)
        rows.append(row)
        cell = None
        if edge and previous:
            history.clear()
            row["interrupted"] = _record(gate.interrupt(edge if edge in ("cut", "reset") else "absent"))
            block += 1
        elif previous and history:
            cell = Interval(int(previous["pts"]), int(frame["pts"]))
        previous = frame
        row["block"] = block
        if frame["status"] != "ok":
            row["decision"] = frame["status"]
        else:
            history.append(extract(frame))
            if len(history) < WINDOW:
                row["decision"] = "warmup"
                continue
            p = _probabilities(_features(history), head)
            row["scores"] = p.tolist()
            second, first = sorted(p)[-2:]
            if first >= PROFILE.min_score and first - second >= PROFILE.min_margin:
                label = int(p.argmax())
                row["decision"] = ("lift", "place", "background")[label]
                scores = None if label == 2 else (float(p[0]), float(p[1]))
                ref = ObservationRef(clip["session"], int(frame["pts"]), frame["index"])
                row["result"] = _record(gate.update(ref, scores, previous_cell=cell))
                continue
            row["decision"] = "ambiguous"
        row["result"] = _record(gate.interrupt(row["decision"]))
        history.clear()
        block += 1
    rows.append({"eof": _record(gate.finish())})
    return rows


def _save(path: Path, value: object) -> str:
    payload = json.dumps(value, sort_keys=True, allow_nan=False).encode()
    with path.open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()


def _reload(output: Path, metadata: dict) -> tuple[np.ndarray, dict]:
    """Verify local consistency. The custodian authenticates the dated seal separately."""
    def read(name: str, limit: int) -> bytes:
        with (output / name).open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"Oversized export: {name}")
        return data

    seal = json.loads(read("sha256.json", 512), object_pairs_hook=_unique)
    _fields(seal, "head.json blind.json")
    package = {}
    for name in seal:
        data = read(name, 256_000 if name == "head.json" else 32_000_000)
        if sha256(data).hexdigest() != seal[name]:
            raise ValueError(f"Digest mismatch: {name}")
        package[name] = json.loads(data, object_pairs_hook=_unique)
    export = package["head.json"]
    head = np.asarray(export.pop("head"))
    if (json.dumps(export, sort_keys=True) != json.dumps(metadata, sort_keys=True)
            or head.shape != (1921, 3) or head.dtype != np.float64 or not np.isfinite(head).all()):
        raise ValueError("Incompatible export")
    blind = package["blind.json"]
    _fields(blind, "model predictions")
    if blind["model"] != seal["head.json"]:
        raise ValueError("Blind model mismatch")
    return head, blind


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", action="store_true", help="Reload and reproduce sealed test only")
    args = parser.parse_args()
    with args.manifest.open("rb") as stream:
        data = stream.read(8_000_001)
    if len(data) > 8_000_000:
        parser.error("Manifest exceeds budget")
    clips = json.loads(data, object_pairs_hook=_unique)
    validate(clips)
    if args.output is None and args.weights is None and not args.verify:
        print("Manifest valid; pixels and authorizations not verified")
        return
    if not args.output or not args.weights:
        parser.error("Run requires --weights and --output")
    from tools.dino_supervised_lab import _identity
    from tools.recognition_lab import _set_opencv

    _set_opencv()
    identity = _identity()
    profile = {k: str(v) if k.endswith("_ns") else v for k, v in asdict(PROFILE).items()}
    metadata = dict(backbone=identity, manifest=sha256(data).hexdigest(), profile=profile,
                    code=sha256(Path(__file__).read_bytes()).hexdigest())
    if args.verify:
        restored, expected = _reload(args.output, metadata)
    else:
        args.output.mkdir(mode=0o700)
    model = DinoV2Embedding(args.weights, letterbox=True)

    def extract(frame):
        return model.extract(_pixels(args.manifest.parent, frame))

    def infer(head):
        start, cpu = perf_counter(), process_time()
        predictions = {c["clip"]: predict(c, extract, head) for c in clips if c["split"] == "test"}
        print(f"test incl. extraction: wall={perf_counter()-start:.6f}s cpu={process_time()-cpu:.6f}s")
        return predictions

    if args.verify:
        if json.dumps(infer(restored), sort_keys=True) != json.dumps(expected["predictions"], sort_keys=True):
            raise ValueError("Blind replay mismatch")
        print("Verified export and blind replay; authenticate dated seal separately")
        return

    start, cpu = perf_counter(), process_time()
    samples = {}
    for split in ("train", "dev"):
        x, y = [], []
        for clip in clips:
            if clip["split"] != split:
                continue
            history = deque(maxlen=WINDOW)
            previous = None
            for frame in clip["frames"]:
                if _boundary(previous, frame) or frame["status"] != "ok":
                    history.clear()
                previous = frame
                if frame["status"] == "ok":
                    history.append(extract(frame))
                    if len(history) == WINDOW:
                        x.append(_features(history))
                        y.append(TARGETS[frame["target"]])
        samples[split] = np.stack(x), np.array(y)
    print(f"train/dev features: wall={perf_counter()-start:.6f}s cpu={process_time()-cpu:.6f}s")
    start, cpu = perf_counter(), process_time()
    head = fit(samples)
    print(f"fit/dev: wall={perf_counter()-start:.6f}s cpu={process_time()-cpu:.6f}s")
    path = args.output / "head.json"
    digest = _save(path, dict(head=head.tolist(), **metadata))
    restored = np.array(json.loads(path.read_bytes())["head"])
    if not np.array_equal(head, restored):
        raise ValueError("Export mismatch")
    predictions = infer(restored)
    seal = _save(args.output / "blind.json", dict(model=digest, predictions=predictions))
    _save(args.output / "sha256.json", {"head.json": digest, "blind.json": seal})


if __name__ == "__main__":
    main()
